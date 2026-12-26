#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙(3차 7판)
#include "modal.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IncludeClosure.h"   // unreadCardWarning — 읽지 않은 인클루드를 말한다([85])
#include "parser/DeckWriter.h"
#include "kw_util.h"
#include "dr_curves.h"   // 이완 곡선 지우기 — 가리키는 카드가 있으면 남긴다
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)

#include <string>
#include <vector>
#include <fstream>
#include <sstream>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/modal]]

using KooRemapper::ConsoleOutput;

// ---------------------------------------------------------------------------
// Modal helpers
// ---------------------------------------------------------------------------

// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
static std::string modal_stripQuotes(const std::string& s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}

static std::string modal_eigmthName(int eigmth) {
    switch (eigmth) {
        case 2:   return "Block Shift Lanczos";
        case 101: return "MCMS (NVH)";
        case 102: return "LOBPCG";
        case 103: return "Fast Lanczos (MPP)";
        default:  return "Method " + std::to_string(eigmth);
    }
}

static std::string modal_generateCards(int nmode, double fmin, double fmax,
                                        double center, int eigmth, int lsolvr) {
    char buf[4096]; int n = 0;
    n += snprintf(buf+n, sizeof(buf)-n,
        "*CONTROL_IMPLICIT_GENERAL\n"
        "$   IMFLAG       DT0    IMFORM      NSBS       IGS    CNSTN      FORM    ZERO_V\n"
        "         1  1.000000         2         1         2         0         0         0\n");
    int lflag = (fmin > 0.0) ? 1 : 0;
    int rflag = (fmax > 0.0) ? 1 : 0;
    n += snprintf(buf+n, sizeof(buf)-n,
        "*CONTROL_IMPLICIT_EIGENVALUE\n"
        "$      NEIG    CENTER     LFLAG    LFTEND     RFLAG    RHTEND    EIGMTH    SHFSCL\n"
        "%10d%s%10d%s%10d%s%10d  0.000000\n",
        nmode, kw_realKeep(center, "%10.4f").c_str(), lflag, kw_realKeep(fmin, "%10.4f").c_str(),
        rflag, kw_realKeep(fmax, "%10.4f").c_str(), eigmth);   // 고정 소수면 fmax 100000 Hz 부터 열한 자다
    n += snprintf(buf+n, sizeof(buf)-n,
        "*CONTROL_IMPLICIT_SOLUTION\n"
        "$   NSOLVR    ILIMIT    MAXREF     DCTOL     ECTOL     RCTOL     LSTOL    ABSTOL\n"
        "        12        11        15  0.001000  0.010000 1.000E+10  0.900000 1.000E-10\n");
    if (lsolvr == 30) {
        n += snprintf(buf+n, sizeof(buf)-n,
            "*CONTROL_IMPLICIT_SOLVER\n"
            "$    LSOLVR    LPRINT     NEGEV     ORDER      DRCM    DRCPRM   AUTOSPC    AUTOTOL\n"
            "        30         0         2         0         4  0.000000         1 1.000E-07\n");
    }
    return std::string(buf, n);
}

// ---------------------------------------------------------------------------
// runModal
// ---------------------------------------------------------------------------

int runModal(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("modal", tabLine));
            return 1;
        }
    }
    // 1. Parse YAML
    std::string modelPath, outPath;
    int    nmode        = 10;
    double fmin         = 0.0;
    double fmax         = 0.0;
    double center       = 0.0;
    int    eigmth       = 2;
    int    lsolvr       = 7;
    bool   fixElform    = false;
    bool   keepDrCurves = false;
    bool   stripMode    = false;

    // Resolve configDir for relative paths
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
        // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
        KooRemapper::YamlKeyGuard keyGuard("modal", {"model", "output", "nmode", "fmin", "fmax", "center", "eigmth", "solver",
                                                     "fix_shell_elform", "keep_dr_curves", "strip"});
        std::string line;
        while (std::getline(yin, line)) {
            std::string t = kw_trim(line);
            if (t.empty() || t[0] == '#') continue;
            size_t colon = t.find(':');
            if (colon == std::string::npos) continue;
            std::string key = kw_trim(t.substr(0, colon));
            if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
            // 예전엔 find('#') 로 따옴표 안 # 까지 잘랐고 따옴표도 떼지 않았다 (output: "x.k" → '"x.k"')
            std::string val = modal_stripQuotes(kw_trim(KooRemapper::yamlStripComment(t.substr(colon+1))));
            // 수 칸은 값 전체가 수일 때만 받는다(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔 std::stoi ·
            //   std::stod 가 앞머리 수만 읽었고(「1,5」 → 1 · rc 0) 수가 아니면 「Unhandled error: stoi」 였다. 빈 값은 글 · 참거짓 칸에서만
            //   「안 준 것」 이고 수 칸의 빈 값(`nmode:`)은 rc 1 이다(2026-12-13 결정 「사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1」)
            if (val.empty() && (key == "model" || key == "output" || key == "fix_shell_elform" || key == "keep_dr_curves" ||
                                key == "strip")) continue;
            if      (key == "model")             modelPath    = val;
            else if (key == "output")            outPath      = val;
            else if (key == "nmode")             nmode        = KooRemapper::yamlInt("nmode", val);
            else if (key == "fmin")              fmin         = KooRemapper::yamlReal("fmin", val);
            else if (key == "fmax")              fmax         = KooRemapper::yamlReal("fmax", val);
            else if (key == "center")            center       = KooRemapper::yamlReal("center", val);
            else if (key == "eigmth")            eigmth       = KooRemapper::yamlInt("eigmth", val);
            else if (key == "solver")            lsolvr       = KooRemapper::yamlInt("solver", val);
            else if (key == "fix_shell_elform")  fixElform    = KooRemapper::yamlBool(key, val, fixElform);
            else if (key == "keep_dr_curves")    keepDrCurves = KooRemapper::yamlBool(key, val, keepDrCurves);
            else if (key == "strip")             stripMode    = KooRemapper::yamlBool(key, val, stripMode);
        }
    }

    if (modelPath.empty()) { console.error("YAML missing 'model' field"); return 1; }
    if (outPath.empty())   { console.error("YAML missing 'output' field"); return 1; }

    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    std::string modelFullPath = resolvePath(modelPath);
    std::string outFullPath   = resolvePath(outPath);
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드와 같은 파일이면 열기 전에 거절한다
    if (KooRemapper::output_guard::refuse("modal", {outFullPath}, KooRemapper::output_guard::configAndModel(yamlFile, modelFullPath), console)) return 1;

    // 2. Read model file
    std::vector<std::string> lines;
    {
        std::ifstream fin(modelFullPath);
        if (!fin.is_open()) { console.error("Cannot open model: " + modelFullPath); return 1; }
        KooRemapper::yamlSkipBOM(fin);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
        std::string ln;
        while (std::getline(fin, ln)) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            lines.push_back(ln);
        }
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelFullPath); !w.empty()) console.warning("[modal] " + w);
    if (const std::string w = KooRemapper::include_closure::unreadCardWarning(modelFullPath, stripMode ? std::vector<std::string>{} :
            std::vector<std::string>{"*CONTROL_BULK_VISCOSITY", "*CONTROL_TIMESTEP"}); !w.empty())
        console.warning("[modal] " + w);   // *CONTROL_IMPLICIT_* · 이완 카드는 아래에서 따로 말한다

    // Strip mode: remove modal keywords and exit
    if (stripMode) {
        console.println("[modal] Model   : " + modelPath);
        console.println("[modal] Output  : " + outPath);
        console.println("[modal] Mode    : STRIP (remove modal keywords)");

        auto removeAndLog = [&](const std::string& kw) {
            size_t before = lines.size();
            lines = kw_removeKeyword(lines, kw);
            if (lines.size() < before) console.println("[modal] Removed : " + kw);
        };
        const std::vector<std::string> strip = {"*CONTROL_IMPLICIT_EIGENVALUE", "*CONTROL_IMPLICIT_GENERAL", "*CONTROL_IMPLICIT_SOLUTION", "*CONTROL_IMPLICIT_SOLVER"};
        for (const auto& kw : strip) removeAndLog(kw);
        warnImplicitLeft(lines, modelFullPath, "modal", strip, console);

        KooRemapper::DeckWriter out_w(outFullPath, KooRemapper::deck_newline::detect(modelFullPath));
        if (!out_w.ok()) { console.error("Cannot write output: " + outFullPath); return 1; }
        std::ostream& out = out_w.stream();
        for (const auto& ln : lines) out << ln << "\n";
        out_w.close();
        console.println("[modal] Done    -> " + outPath);
        return 0;
    }

    // Console header
    console.println("[modal] Model   : " + modelPath);
    console.println("[modal] Output  : " + outPath);
    {
        std::string freqRange = (fmin > 0.0 || fmax > 0.0)
            ? " (" + std::to_string((int)fmin) + " ~ " + std::to_string((int)fmax) + " Hz)"
            : " (no frequency limits)";
        console.println("[modal] Modes   : " + std::to_string(nmode) + freqRange);
    }
    console.println("[modal] Method  : " + modal_eigmthName(eigmth) + " (EIGMTH=" + std::to_string(eigmth) + ")");
    console.println("[modal] Solver  : " + std::to_string(lsolvr) + (lsolvr == 30 ? " (MUMPS)" : " (default)"));

    // 3. Remove explicit-only blocks — 이완을 꺼 둔 덱(IDRFLG -999)은 이완 카드 · 곡선을 그대로 둔다
    const DrCards dr = readDrCards(lines, modelFullPath, "modal", console);
    const bool drOff = dr.off;
    size_t before;
    before = lines.size();
    if (!drOff) lines = kw_removeKeyword(lines, "*CONTROL_DYNAMIC_RELAXATION");
    if (lines.size() < before) console.println("[modal] Removed : *CONTROL_DYNAMIC_RELAXATION");

    before = lines.size();
    lines = kw_removeKeyword(lines, "*CONTROL_BULK_VISCOSITY");
    if (lines.size() < before) console.println("[modal] Removed : *CONTROL_BULK_VISCOSITY");

    before = lines.size();
    if (!drOff) lines = kw_removeKeyword(lines, "*DATABASE_BINARY_D3DRLF");
    if (lines.size() < before) console.println("[modal] Removed : *DATABASE_BINARY_D3DRLF");

    // 4. Remove DR curves (SIDR=1) unless keep_dr_curves — 가리키는 카드가 있는 곡선은 남긴다
    if (!keepDrCurves && !drOff) dropDrCurves(lines, modelFullPath, "modal", console);
    if (!drOff) warnDrLeft(lines, modelFullPath, "modal", dr, keepDrCurves ? 0 : 1, console);

    // 5. Modify CONTROL_TIMESTEP (DT2MS=0, TSSFAC=0.9)
    if (kw_modifyTimestep(lines))
        console.println("[modal] Modified: *CONTROL_TIMESTEP (DT2MS=0.0, TSSFAC=0.90)");

    // 6. Shell ELFORM=16 check/fix
    {
        std::vector<std::string> warnings;
        kw_checkShellElform(lines, fixElform, warnings);
        for (const auto& w : warnings) console.println(w);
    }

    // 7. Remove existing CONTROL_IMPLICIT_* blocks, then re-insert fresh ones
    {
        static const std::vector<std::string> replaced = {"*CONTROL_IMPLICIT_GENERAL", "*CONTROL_IMPLICIT_DYNAMICS", "*CONTROL_IMPLICIT_SOLUTION",
            "*CONTROL_IMPLICIT_AUTO", "*CONTROL_IMPLICIT_STABILIZATION", "*CONTROL_IMPLICIT_SOLVER", "*CONTROL_IMPLICIT_EIGENVALUE", "*CONTROL_IMPLICIT_BUCKLE", "*CONTROL_IMPLICIT_FORMING",
            "*CONTROL_IMPLICIT_ROTATIONAL_DYNAMICS"};
        warnImplicitLeft(lines, modelFullPath, "modal", replaced, console);
        bool hadImplicit = false;
        for (const auto& ln : lines) {
            std::string up = kw_upper(kw_trim(ln));
            if (KooRemapper::deckscan::isKeywordLine(ln) && up.rfind("*CONTROL_IMPLICIT_", 0) == 0) { hadImplicit = true; break; }
        }
        if (hadImplicit) {
            console.warning("[modal] *CONTROL_IMPLICIT_* already exists. Replacing...");
            for (const auto& kw : replaced) lines = kw_removeKeyword(lines, kw);
        }
    }

    // 8. Generate and insert modal CONTROL cards
    std::string modalCards = modal_generateCards(nmode, fmin, fmax, center, eigmth, lsolvr);
    kw_insertBeforeEnd(lines, modalCards);
    console.println("[modal] Inserted: *CONTROL_IMPLICIT_GENERAL");
    {
        std::string freq = "";
        if (fmin > 0.0 || fmax > 0.0)
            freq = " (NEIG=" + std::to_string(nmode) + ", " +
                   std::to_string((int)fmin) + "~" + std::to_string((int)fmax) + " Hz)";
        else
            freq = " (NEIG=" + std::to_string(nmode) + ", no freq limits)";
        console.println("[modal] Inserted: *CONTROL_IMPLICIT_EIGENVALUE" + freq);
    }
    console.println("[modal] Inserted: *CONTROL_IMPLICIT_SOLUTION");
    if (lsolvr == 30)
        console.println("[modal] Inserted: *CONTROL_IMPLICIT_SOLVER (MUMPS)");

    // 9. Write output
    KooRemapper::DeckWriter out_w(outFullPath, KooRemapper::deck_newline::detect(modelFullPath));
    if (!out_w.ok()) { console.error("Cannot write output: " + outFullPath); return 1; }
    std::ostream& out = out_w.stream();
    for (const auto& ln : lines) out << ln << "\n";
    out_w.close();
    console.println("[modal] Done    -> " + outPath);
    return 0;
}
