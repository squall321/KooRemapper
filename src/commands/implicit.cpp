#include "implicit.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IncludeClosure.h"   // FlatDeck — flatten_includes(2026-10-17)
#include <cctype>
#include "parser/DeckWriter.h"
#include "kw_util.h"
#include "dr_curves.h"   // 이완 곡선 지우기 — 가리키는 카드가 있으면 남긴다
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)

#include <string>
#include <set>
#include <vector>
#include <fstream>
#include <sstream>
#include <algorithm>
#include <cstdio>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/implicit]]

using KooRemapper::ConsoleOutput;

// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
static std::string impl_stripQuotes(const std::string& s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}

// ---------------------------------------------------------------------------
// Generate the *CONTROL_IMPLICIT_* block set as a string
// ---------------------------------------------------------------------------

static std::string impl_generateImplicitCards(
        const std::string& mode, int level, double endtime,
        double dctolOvr, double ectolOvr, double dt0Ovr, double dtmaxOvr,
        int nsolvrOvr, int kfailOvr, int lsolvrOvr, double rctolOvr,
        int stabOvr,
        double stabScaleOvr,
        int arcOvr) {
    struct LP { int nsolvr,ilimit,maxref,iteopt,kfail,lsolvr;
                double dctol,ectol,lstol,rctol,dt0f,dtmaxf,dtminf;
                bool stab,arcl; double stabScale; };
    static const LP lv[8] = {
        {12,11,10,11,0, 7, 0.005,0.050,0.90,1e10, 1./100,  1./20,   1./1000,   false,false,1.0},
        {12,11,15,11,0, 7, 0.001,0.010,0.90,1e10, 1./500,  1./100,  1./10000,  false,false,1.0},
        {12,15,20,11,0, 7, 0.001,0.010,0.95,1e10, 1./1000, 1./200,  1./10000,  false,false,1.0},
        {-2,20,25,11,3, 7, 0.001,0.010,0.95,1e10, 1./2000, 1./500,  1./100000, false,false,1.0},
        {-2,25,30,15,5, 7, 0.001,0.005,0.99,1e10, 1./5000, 1./1000, 1./100000, true, false,1.0},
        {-2,30,40,15,8, 30,0.0005,0.002,0.99,0.1, 1./10000,1./2000, 1./100000, true, false,1.0},
        {-2,40,50,20,15,30,0.0001,0.001,0.99,0.01,1./50000,1./10000,1./1000000,true, false,1.0},
        { 7,40,50,20,15,30,0.0001,0.001,0.99,0.01,1./50000,1./10000,1./1000000,true, true, 1.0},
    };
    int idx = std::max(0, std::min(7, level-1));
    const LP& p = lv[idx];
    int    nsolvr    = (nsolvrOvr!=0)   ? nsolvrOvr    : p.nsolvr;
    double dctol     = (dctolOvr>0)     ? dctolOvr     : p.dctol;
    double ectol     = (ectolOvr>0)     ? ectolOvr     : p.ectol;
    double rctol     = (rctolOvr>0)     ? rctolOvr     : p.rctol;
    double dt0       = (dt0Ovr>0)       ? dt0Ovr       : endtime*p.dt0f;
    double dtmax     = (dtmaxOvr>0)     ? dtmaxOvr     : endtime*p.dtmaxf;
    double dtmin     = -(endtime*p.dtminf);
    int    kfail     = (kfailOvr>=0)    ? kfailOvr     : p.kfail;
    int    lsolvr    = (lsolvrOvr>0)    ? lsolvrOvr    : p.lsolvr;
    bool   stab      = (stabOvr>=0)     ? (stabOvr>0)  : p.stab;
    double stabScale = (stabScaleOvr>0) ? stabScaleOvr : p.stabScale;
    bool   arcl      = (arcOvr>=0)      ? (arcOvr>0)   : p.arcl;
    int    imass     = (mode=="dynamic") ? 1 : 0;
    double gamma     = (mode=="dynamic") ? 0.6  : 0.5;
    double beta      = (mode=="dynamic") ? 0.30 : 0.25;

    if (arcl && (nsolvr < 6 || nsolvr > 9)) nsolvr = 7;

    char rctolBuf[12];
    if (rctol >= 1e9) snprintf(rctolBuf, sizeof(rctolBuf), " 1.000E+10");
    else              snprintf(rctolBuf, sizeof(rctolBuf), "%10.3E", rctol);

    // 고정 소수 여섯 자리는 DT0 4e-7 · 허용값 1e-7 을 0 으로 만든다 — 0 은 「솔버가 고른다」 · 「기본값」 이다(2026-12-23)
    const std::string dt0Cell = dt0Ovr > 0 ? kw_realKeep(dt0, "%10.6f") : kw_realNear(dt0, "%10.6f");
    char buf[2048];
    int n = snprintf(buf, sizeof(buf),
        "*CONTROL_IMPLICIT_GENERAL\n"
        "$   IMFLAG       DT0    IMFORM      NSBS       IGS    CNSTN      FORM    ZERO_V\n"
        "         1%s         2         1         2         0         0         0\n"
        "*CONTROL_IMPLICIT_DYNAMICS\n"
        "$    IMASS     GAMMA      BETA    TDYBIR    TDYDTH    TDYBUR     IRATE\n"
        "%10d%10.6f%10.6f       0.0 1.000E+28 1.000E+28         0\n"
        "*CONTROL_IMPLICIT_SOLUTION\n"
        "$   NSOLVR    ILIMIT    MAXREF     DCTOL     ECTOL     RCTOL     LSTOL    ABSTOL\n"
        "%10d%10d%10d%s%s%s%10.6f 1.000E-10\n",
        dt0Cell.c_str(),
        imass, gamma, beta,
        nsolvr, p.ilimit, p.maxref, kw_realKeep(dctol, "%10.6f").c_str(), kw_realKeep(ectol, "%10.6f").c_str(), rctolBuf, p.lstol);

    if (arcl) {
        n += snprintf(buf+n, sizeof(buf)-n,
            "$    DNORM    DIVERG     ISTIF   NLPRINT    NLNORM   D3ITCTL     CPCHK\n"
            "         0         0         1         0         0         0         0\n"
            "$   ARCCTL    ARCDIR    ARCLEN    ARCMTH    ARCDMP    ARCPSI    ARCALF    ARCTIM\n"
            "         0         0  0.000000         1         2  0.000000  0.000000  0.000000\n");
    }

    n += snprintf(buf+n, sizeof(buf)-n,
        "*CONTROL_IMPLICIT_AUTO\n"
        "$    IAUTO    ITEOPT    ITEWIN     DTMIN     DTMAX     DTEXP     KFAIL    KCYCLE\n"
        "         1%10d         5%10.3E%10.3E       0.0%10d         0\n",
        p.iteopt, dtmin, dtmax, kfail);

    if (stab) {
        n += snprintf(buf+n, sizeof(buf)-n,
            "*CONTROL_IMPLICIT_STABILIZATION\n"
            "$       IAS     SCALE    TSTART      TEND\n"
            "         1%s       0.0 1.000E+28\n",
            kw_realKeep(stabScale, "%10.6f").c_str());
    }

    n += snprintf(buf+n, sizeof(buf)-n,
        "*CONTROL_IMPLICIT_SOLVER\n"
        "$    LSOLVR    LPRINT     NEGEV     ORDER      DRCM    DRCPRM   AUTOSPC   AUTOTOL\n"
        "%10d         0         2         0         4       0.0         1       0.0\n",
        lsolvr);

    return std::string(buf);
}

// ---------------------------------------------------------------------------
// runExplicit
// ---------------------------------------------------------------------------

int runExplicit(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("explicit", tabLine));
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
    bool keepDrCurves = false;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard keyGuard("explicit", {"model", "output", "keep_dr_curves", "flatten_includes"});

    std::string line;
    while (std::getline(f, line)) {
        std::string t = kw_trim(line);
        if (t.empty() || t[0] == '#') continue;
        size_t cp = t.find(':');
        if (cp == std::string::npos) continue;
        std::string key = kw_trim(t.substr(0, cp));
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
        // 예전엔 find('#') 로 따옴표 안 # 까지 잘랐고 따옴표도 떼지 않았다 (output: "x.k" → '"x.k"')
        std::string val = impl_stripQuotes(kw_trim(KooRemapper::yamlStripComment(t.substr(cp + 1))));
        if (val.empty()) continue;
        if      (key == "model")           modelFile  = val;
        else if (key == "output")          outputFile = val;
        else if (key == "keep_dr_curves")  keepDrCurves = KooRemapper::yamlBool(key, val, keepDrCurves);
        else if (key == "flatten_includes") { bool ok = true; flattenIncludes = KooRemapper::yamlBoolValue(val, ok); if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)"); }
    }

    if (modelFile.empty())  { console.error("explicit YAML: 'model' not specified");  return 1; }
    if (outputFile.empty()) { console.error("explicit YAML: 'output' not specified"); return 1; }

    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    std::string modelPath = resolvePath(modelFile);
    std::string outPath   = resolvePath(outputFile);
    // ★`flatten_includes`(2026-10-17) — 인클루드 닫힘을 펼친 덱을 읽어 거기서 지운다 · 산출은 홀로 선다
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드와 같은 파일이면 열기 전에 거절한다
    if (KooRemapper::output_guard::refuse("explicit", {outPath}, KooRemapper::output_guard::configAndModel(yamlFile, modelPath), console)) return 1;
    const std::string modelOrig = modelPath;
    KooRemapper::include_closure::FlatDeck flat;
    if (flattenIncludes) {
        std::string why;
        if (!flat.make(modelPath, why)) { console.error("[explicit] flatten_includes: " + why); return 1; }
        if (flat.active()) {
            console.println("[explicit] flatten_includes: 인클루드 " + std::to_string(flat.files()) +
                            "개를 펼쳐 한 덱으로 고친다 — 산출은 홀로 선다");
            modelPath = flat.path();
        }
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
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelPath); !w.empty()) console.warning("[explicit] " + w);
    const DrCards dr = readDrCards(lines, modelPath, "explicit", console);
    const bool drOff = dr.off;   // 이완을 꺼 둔 덱(IDRFLG -999)은 이완 카드 · 곡선을 그대로 둔다
    // ★지울 카드가 인클루드 안에 있으면 주 덱만 지운 덱이 「explicit 덱」이 아니다(2026-10-17 실측 — 인클루드의
    //   *CONTROL_IMPLICIT_* 다섯 장이 그대로 남았다). 펼치지 않았으면 그 카드를 찾아 멈춘다.
    if (!flat.active()) {
        const auto clo = KooRemapper::include_closure::read(modelPath, lines);
        if (const std::string w = KooRemapper::include_closure::unreadWarning(modelPath, "지울 카드가 그 안에 있으면 그대로 남는다"); !w.empty()) console.warning("[explicit] " + w);
        for (const auto& fl : clo.files)
            for (const auto& l : fl.lines) {
                if (l.empty() || l[0] != '*') continue;
                std::string up = kw_trim(l);
                for (auto& c : up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
                if (up.rfind("*CONTROL_IMPLICIT", 0) == 0) {
                    console.error("[explicit] 지울 카드 " + up + " 가 인클루드 「" + fl.path + "」 안에 있다 — 주 덱만 "
                                  "고치면 그대로 남는다. `flatten_includes: true` 를 주면 닫힘을 펼쳐 한 덱에서 지운다");
                    return 1;
                }
            }
        // 이완 카드는 implicit · modal 과 같은 글로 말한다(2026-12-23)
        if (const std::string left = drOff ? std::string() : drLeftInIncludes(lines, modelPath); !left.empty()) {
            console.error("[explicit] " + left + ". `flatten_includes: true` 를 주면 닫힘을 펼쳐 한 덱에서 지운다");
            return 1;
        }
    }

    console.println("[explicit] Model   : " + modelPath);
    console.println("[explicit] Output  : " + outPath);
    console.println("[explicit] Stripping implicit/DR/modal keywords...");

    auto removeAndLog = [&](const std::string& kw) {
        size_t before = lines.size();
        lines = kw_removeKeyword(lines, kw);
        if (lines.size() < before) console.println("[explicit] Removed : " + kw);
    };

    if (!drOff) {
        removeAndLog("*CONTROL_DYNAMIC_RELAXATION");
        removeAndLog("*DATABASE_BINARY_D3DRLF");
    }
    removeAndLog("*CONTROL_IMPLICIT_GENERAL");
    removeAndLog("*CONTROL_IMPLICIT_DYNAMICS");
    removeAndLog("*CONTROL_IMPLICIT_SOLUTION");
    removeAndLog("*CONTROL_IMPLICIT_AUTO");
    removeAndLog("*CONTROL_IMPLICIT_STABILIZATION");
    removeAndLog("*CONTROL_IMPLICIT_SOLVER");
    removeAndLog("*CONTROL_IMPLICIT_BUCKLE");
    removeAndLog("*CONTROL_IMPLICIT_FORMING");
    removeAndLog("*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS");
    removeAndLog("*CONTROL_IMPLICIT_EIGENVALUE");

    if (!keepDrCurves && !drOff) dropDrCurves(lines, modelPath, "explicit", console);
    if (!drOff) warnDrLeft(lines, modelPath, "explicit", dr, keepDrCurves ? 0 : 1, console);

    KooRemapper::DeckWriter out_w(outPath, KooRemapper::deck_newline::detect(modelOrig));
    if (!out_w.ok()) { console.error("Cannot write output: " + outPath); return 1; }
    std::ostream& out = out_w.stream();
    for (const auto& ln : lines) out << ln << "\n";
    out_w.close();
    console.println("[explicit] Done    -> " + outPath);
    return 0;
}

// ---------------------------------------------------------------------------
// runImplicit
// ---------------------------------------------------------------------------

int runImplicit(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("implicit", tabLine));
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
    std::string mode = "static";
    int level = 2;
    double endtimeYaml = -1.0;
    double dctolOvr=-1.0, ectolOvr=-1.0, dt0Ovr=-1.0, dtmaxOvr=-1.0, rctolOvr=-1.0;
    double stabScaleOvr = 0.0;
    int nsolvrOvr = 0, kfailOvr = -1, lsolvrOvr = 0, stabOvr = -1, arcOvr = -1;
    bool fixShellElform = false;
    bool keepDrCurves   = false;
    bool stripMode      = false;
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard keyGuard("implicit", {"model", "output", "mode", "level", "endtime", "dctol", "ectol", "dt0", "dtmax",
        "nsolvr", "kfail", "lsolvr", "rctol", "stab", "stab_scale", "arc_length", "fix_shell_elform", "keep_dr_curves", "strip"});
    static const std::set<std::string> kNotNegative = {"endtime", "dctol", "ectol", "rctol", "dt0", "dtmax", "kfail", "lsolvr", "stab_scale"};
    std::string negatives;   // 음수를 적은 칸 — 아래에서 쓰지 않는다

    std::string line;
    while (std::getline(f, line)) {
        std::string tr = kw_trim(line);
        if (tr.empty() || tr[0]=='#') continue;
        size_t cp = tr.find(':');
        if (cp==std::string::npos) continue;
        std::string key = kw_trim(tr.substr(0,cp));
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
        // 예전엔 find('#') 로 따옴표 안 # 까지 잘랐고 따옴표도 떼지 않았다 (mode: "static" → 오류)
        std::string val = impl_stripQuotes(kw_trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));
        // 수 칸은 값 전체가 수일 때만 받는다(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔 둘레의 말없는
        //   catch(...) 가 못 읽은 값을 버리고 std::stoi · std::stod 가 앞머리 수만 읽었다(「1,5」 → 1 · rc 0). 빈 값은 글 · 참거짓 칸에서만
        //   「안 준 것」 이고 수 칸의 빈 값(`level:`)은 rc 1 이다(2026-12-13 결정 「사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1」)
        if (val.empty() && (key=="model" || key=="output" || key=="mode" || key=="stab" || key=="arc_length" ||
                            key=="fix_shell_elform" || key=="keep_dr_curves" || key=="strip")) continue;
        if      (key=="model")   modelFile  = val;
        else if (key=="output")  outputFile = val;
        else if (key=="mode")    mode = val;
        else if (key=="level")   level = KooRemapper::yamlInt("level", val);
        else if (key=="endtime") endtimeYaml = KooRemapper::yamlReal("endtime", val);
        else if (key=="dctol")   dctolOvr  = KooRemapper::yamlReal("dctol", val);
        else if (key=="ectol")   ectolOvr  = KooRemapper::yamlReal("ectol", val);
        else if (key=="dt0")     dt0Ovr    = KooRemapper::yamlReal("dt0", val);
        else if (key=="dtmax")   dtmaxOvr  = KooRemapper::yamlReal("dtmax", val);
        else if (key=="nsolvr")     nsolvrOvr    = KooRemapper::yamlInt("nsolvr", val);
        else if (key=="kfail")      kfailOvr     = KooRemapper::yamlInt("kfail", val);
        else if (key=="lsolvr")     lsolvrOvr    = KooRemapper::yamlInt("lsolvr", val);
        else if (key=="rctol")      rctolOvr     = KooRemapper::yamlReal("rctol", val);
        else if (key=="stab")       { if (!KooRemapper::yamlBlank(val)) stabOvr = KooRemapper::yamlBool(key, val, false) ? 1 : 0; }
        else if (key=="stab_scale")  stabScaleOvr = KooRemapper::yamlReal("stab_scale", val);
        else if (key=="arc_length") { if (!KooRemapper::yamlBlank(val)) arcOvr = KooRemapper::yamlBool(key, val, false) ? 1 : 0; }
        else if (key=="fix_shell_elform") fixShellElform = KooRemapper::yamlBool(key, val, fixShellElform);
        else if (key=="keep_dr_curves")   keepDrCurves   = KooRemapper::yamlBool(key, val, keepDrCurves);
        else if (key=="strip") stripMode = KooRemapper::yamlBool(key, val, stripMode);
        if (kNotNegative.count(key) && KooRemapper::yamlReal(key, val) < 0) negatives += (negatives.empty() ? "" : " · ") + key + ": " + val;
    }

    if (modelFile.empty())  { console.error("implicit YAML: 'model' not specified");  return 1; }
    if (outputFile.empty()) { console.error("implicit YAML: 'output' not specified"); return 1; }
    if (!stripMode && (level<1||level>8))   { console.error("implicit: level must be 1~8"); return 1; }
    if (!stripMode && mode!="static"&&mode!="dynamic") {
        console.error("implicit: mode must be 'static' or 'dynamic'"); return 1;
    }
    if (!stripMode && !negatives.empty()) console.warning(kw_negativeOverrideNote("implicit", negatives, level));

    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    std::string modelPath = resolvePath(modelFile);
    std::string outPath   = resolvePath(outputFile);
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드와 같은 파일이면 열기 전에 거절한다
    if (KooRemapper::output_guard::refuse("implicit", {outPath}, KooRemapper::output_guard::configAndModel(yamlFile, modelPath), console)) return 1;

    std::vector<std::string> lines;
    {
        std::ifstream mf(modelPath);
        if (!mf.is_open()) { console.error("Cannot open model: " + modelPath); return 1; }
        KooRemapper::yamlSkipBOM(mf);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
        std::string ln;
        while (std::getline(mf, ln)) lines.push_back(ln);
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelPath); !w.empty()) console.warning("[implicit] " + w);
    if (const std::string w = KooRemapper::include_closure::unreadCardWarning(modelPath, stripMode ? std::vector<std::string>{"*CONTROL_IMPLICIT"} :
            std::vector<std::string>{"*CONTROL_BULK_VISCOSITY", "*CONTROL_DYNAMICS", "*CONTROL_TIMESTEP", "*CONTROL_TERMINATION"}); !w.empty())
        console.warning("[implicit] " + w);   // *CONTROL_IMPLICIT_* · 이완 카드는 아래에서 따로 말한다

    if (stripMode) {
        console.println("[implicit] Model   : " + modelPath);
        console.println("[implicit] Output  : " + outPath);
        console.println("[implicit] Mode    : STRIP (remove implicit keywords)");

        auto removeAndLog = [&](const std::string& kw) {
            size_t before = lines.size();
            lines = kw_removeKeyword(lines, kw);
            if (lines.size() < before) console.println("[implicit] Removed : " + kw);
        };
        removeAndLog("*CONTROL_IMPLICIT_GENERAL");
        removeAndLog("*CONTROL_IMPLICIT_DYNAMICS");
        removeAndLog("*CONTROL_IMPLICIT_SOLUTION");
        removeAndLog("*CONTROL_IMPLICIT_AUTO");
        removeAndLog("*CONTROL_IMPLICIT_STABILIZATION");
        removeAndLog("*CONTROL_IMPLICIT_SOLVER");
        removeAndLog("*CONTROL_IMPLICIT_BUCKLE");
        removeAndLog("*CONTROL_IMPLICIT_FORMING");
        removeAndLog("*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS");
        removeAndLog("*CONTROL_IMPLICIT_EIGENVALUE");

        KooRemapper::DeckWriter out_w(outPath, KooRemapper::deck_newline::detect(modelPath));
        if (!out_w.ok()) { console.error("Cannot write output: " + outPath); return 1; }
        std::ostream& out = out_w.stream();
        for (const auto& ln : lines) out << ln << "\n";
        out_w.close();
        console.println("[implicit] Done    -> " + outPath);
        return 0;
    }

    static const char* levelNames[8] = {"공격적","표준","안정","수렴우선","강건","고강건","최대안정","좌굴/스냅스루"};
    static const double dtmaxF[8]  = {1./20,1./100,1./200,1./500,1./1000,1./2000,1./10000,1./10000};
    static const int    nsolvrL[8] = {12,12,12,-2,-2,-2,-2,7};
    static const double dctolL[8]  = {0.005,0.001,0.001,0.001,0.001,0.0005,0.0001,0.0001};
    static const int    kfailL[8]  = {0,0,0,3,5,8,15,15};
    static const int    lsolvrL[8] = {7,7,7,7,7,30,30,30};
    static const bool   stabL[8]   = {false,false,false,false,true,true,true,true};
    static const double rctolL[8]  = {1e10,1e10,1e10,1e10,1e10,0.1,0.01,0.01};
    static const bool   arclL[8]   = {false,false,false,false,false,false,false,true};
    int li = level-1;

    console.println("[implicit] Model   : " + modelPath);
    console.println("[implicit] Output  : " + outPath);
    console.println("[implicit] Mode    : " + mode +
                    " (IMASS=" + (mode=="static"?"0":"1") + ")");

    if (endtimeYaml == 0.0) {   // 예전엔 DT0 · DTMAX 가 0 인 카드를 말없이 적었다(2026-12-26)
        console.warning("[implicit] endtime: 0 은 쓰지 않는다 — 시간 간격(DT0 · DTMAX)이 종료 시간의 몫이라 0 이 된다. 안 적은 것으로 보고 덱의 종료 시간을 쓴다");
        endtimeYaml = -1.0;
    }
    double endtime = endtimeYaml;
    std::string endtimeSource;
    if (endtime < 0) {
        double modelEnd = kw_readEndtime(lines);
        if (modelEnd > 0.0) {
            endtime = modelEnd; endtimeSource = "from model";
        } else if (modelEnd == 0.0) {
            console.warning("[implicit] endtim=0 detected (DR mode). Add 'endtime:' to YAML. Using 1.0 as fallback.");
            endtime = 1.0; endtimeSource = "fallback=1.0";
        } else {
            console.warning("[implicit] *CONTROL_TERMINATION not found. Add 'endtime:' to YAML. Using 1.0 as fallback.");
            endtime = 1.0; endtimeSource = "fallback=1.0";
        }
    } else {
        endtimeSource = "from YAML";
    }

    int    dispNsolvr = (nsolvrOvr!=0) ? nsolvrOvr : nsolvrL[li];
    double dispDctol  = (dctolOvr>0)   ? dctolOvr  : dctolL[li];
    double dispDtmax  = (dtmaxOvr>0)   ? dtmaxOvr  : endtime*dtmaxF[li];
    int    dispKfail  = (kfailOvr>=0)  ? kfailOvr  : kfailL[li];
    int    dispLsolvr = (lsolvrOvr>0)  ? lsolvrOvr : lsolvrL[li];
    bool   dispStab   = (stabOvr>=0)   ? (stabOvr>0): stabL[li];
    double dispRctol  = (rctolOvr>0)   ? rctolOvr  : rctolL[li];
    bool   dispArcl   = (arcOvr>=0)    ? (arcOvr>0) : arclL[li];
    if (dispArcl && (dispNsolvr < 6 || dispNsolvr > 9)) dispNsolvr = 7;

    char lvBuf[256];
    int ln = snprintf(lvBuf, sizeof(lvBuf),
        "[implicit] Level   : %d (%s)  NSOLVR=%d  DCTOL=%.6g  DTMAX=%.6g",
        level, levelNames[li], dispNsolvr, dispDctol, dispDtmax);
    if (dispKfail  > 0)   ln += snprintf(lvBuf+ln, sizeof(lvBuf)-ln, "  +KFAIL=%d", dispKfail);
    if (dispStab)         ln += snprintf(lvBuf+ln, sizeof(lvBuf)-ln, "  +STAB");
    if (dispLsolvr == 30) ln += snprintf(lvBuf+ln, sizeof(lvBuf)-ln, "  +MUMPS");
    if (dispRctol  < 1e9) ln += snprintf(lvBuf+ln, sizeof(lvBuf)-ln, "  +RCTOL=%.4g", dispRctol);
    if (dispArcl)         ln += snprintf(lvBuf+ln, sizeof(lvBuf)-ln, "  +ARC-LENGTH");
    console.println(lvBuf);
    char etBuf[80];
    snprintf(etBuf, sizeof(etBuf), "[implicit] Endtime : %g (%s)", endtime, endtimeSource.c_str());
    console.println(etBuf);

    auto removeAndLog = [&](const std::string& kw) {
        size_t before = lines.size();
        lines = kw_removeKeyword(lines, kw);
        if (lines.size() < before) console.println("[implicit] Removed : " + kw);
    };
    const DrCards dr = readDrCards(lines, modelPath, "implicit", console);
    const bool drOff = dr.off;   // 이완을 꺼 둔 덱(IDRFLG -999)은 이완 카드 · 곡선을 그대로 둔다
    if (!drOff) removeAndLog("*CONTROL_DYNAMIC_RELAXATION");
    removeAndLog("*CONTROL_BULK_VISCOSITY");
    if (!drOff) removeAndLog("*DATABASE_BINARY_D3DRLF");
    removeAndLog("*CONTROL_DYNAMICS");

    if (!keepDrCurves && !drOff) dropDrCurves(lines, modelPath, "implicit", console);
    if (!drOff) warnDrLeft(lines, modelPath, "implicit", dr, keepDrCurves ? 0 : 1, console);

    if (kw_modifyTimestep(lines))
        console.println("[implicit] Modified: *CONTROL_TIMESTEP (DT2MS=0.0, TSSFAC=0.90)");

    if (endtimeYaml > 0) {
        double oldEnd = kw_readEndtime(lines);
        if (kw_modifyTermination(lines, endtimeYaml)) {
            char buf[128];
            snprintf(buf, sizeof(buf),
                "[implicit] Modified: *CONTROL_TERMINATION (endtim: %g -> %g)", oldEnd, endtimeYaml);
            console.println(buf);
        }
    }

    std::vector<std::string> shellWarnings;
    kw_checkShellElform(lines, fixShellElform, shellWarnings);
    for (const auto& w : shellWarnings) console.println(w);
    if (fixShellElform && !shellWarnings.empty())
        console.println("[implicit] Fixed   : ELFORM=16 -> 2 in *SECTION_SHELL");

    {
        static const std::vector<std::string> replaced = {"*CONTROL_IMPLICIT_GENERAL", "*CONTROL_IMPLICIT_DYNAMICS", "*CONTROL_IMPLICIT_SOLUTION",
            "*CONTROL_IMPLICIT_AUTO", "*CONTROL_IMPLICIT_STABILIZATION", "*CONTROL_IMPLICIT_SOLVER", "*CONTROL_IMPLICIT_BUCKLE", "*CONTROL_IMPLICIT_FORMING",
            "*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS"};
        warnImplicitLeft(lines, modelPath, "implicit", replaced, console);
        bool hadImplicit = false;
        for (const auto& l : lines)
            if (kw_upper(kw_trim(l)).rfind("*CONTROL_IMPLICIT",0)==0) { hadImplicit=true; break; }
        if (hadImplicit) {
            console.warning("[implicit] *CONTROL_IMPLICIT_* already exists. Replacing...");
            for (const auto& kw : replaced) lines = kw_removeKeyword(lines, kw);
        }
    }

    std::string implCards = impl_generateImplicitCards(
        mode, level, endtime, dctolOvr, ectolOvr, dt0Ovr, dtmaxOvr,
        nsolvrOvr, kfailOvr, lsolvrOvr, rctolOvr, stabOvr, stabScaleOvr, arcOvr);
    kw_insertBeforeEnd(lines, implCards);
    {
        std::string msg = "[implicit] Inserted: *CONTROL_IMPLICIT_GENERAL/DYNAMICS/SOLUTION/AUTO";
        if ((stabOvr>=0)?(stabOvr>0):stabL[li])              msg += "  +STABILIZATION";
        if (((lsolvrOvr>0)?lsolvrOvr:lsolvrL[li]) == 30)     msg += "  +SOLVER(MUMPS)";
        if ((arcOvr>=0)?(arcOvr>0):arclL[li])                msg += "  +ARC-LENGTH(Crisfield)";
        console.println(msg);
    }

    KooRemapper::DeckWriter out_w(outPath, KooRemapper::deck_newline::detect(modelPath));
    if (!out_w.ok()) { console.error("Cannot write output: " + outPath); return 1; }
    std::ostream& out = out_w.stream();
    for (const auto& ln : lines) out << ln << "\n";
    out_w.close();
    console.println("[implicit] Done    -> " + outPath);
    return 0;
}
