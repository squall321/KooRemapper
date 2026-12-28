#include "util/WindowsApi.h"

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/meshfix]]
#include "parser/FoamReference.h"   // 기준 형상 카드가 산출의 메시와 맞나
#include "parser/DeckWriter.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IncludeClosure.h"   // sameFile — polish 임시 파일의 폴더가 산출 폴더인지(2026-11-07)
#include "parser/ElemRefScan.h"   // 지울 사면체를 가리키는 카드(2026-12-05 · K2)
#include "parser/DeckScan.h"          // keywordToken·kwBare — 흘려 읽으며 블록을 고른다
#include "parser/ElementCardLayout.h"   // deckFieldWidth — 덱이 선언한 칸 폭을 따른다
#include "parser/IncludeScan.h"   // scanFile — 흘려 읽어 인클루드가 있나만 본다
#include "parser/IdAllocator.h"   // 인클루드 닫힘 · 못 본 자리 경고
#include "parser/NodeRefs.h"      // 지울 절점을 가리키는 카드 — 칸 자리 정본(`info --strict` 와 같은 함수)
#include "assembly/MergeMaterial.h"    // solvedAgainstDeck — 절점을 `&변수` 로 가리키는 칸(2026-12-28)
#include "assembly/ModelAssembler.h"   // forEachElementCard — 지울 변형 카드의 덧카드 줄까지(2026-12-04)
#include "parser/NewNodeRefs.h"   // 새 형상 경고(사용자 결정 A4)
#include "commands/meshfix.h"
#include "core/Mesh.h"
#include "core/Element.h"
#include "core/Node.h"
#include "parser/KFileReader.h"
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "util/Timer.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)

#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include <map>
#include <set>
#include <array>
#include <algorithm>
#include <limits>
#include <queue>
#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <cctype>
#include <cerrno>
#include <cstring>
#include <chrono>
#include <deque>
#ifndef _WIN32
#include <unistd.h>   // readlink (findGmshExe, POSIX)
#include <fcntl.h>    // gmsh 로그 · 관(runGmsh 상한 — B9)
#include <poll.h>
#include <signal.h>
#include <sys/resource.h>
#include <sys/types.h>
#include <sys/wait.h>
#ifdef __linux__
#include <sys/prctl.h>   // PR_SET_PDEATHSIG — 이 프로세스가 죽으면 gmsh 도
#endif
#endif

namespace fs = std::filesystem;
using namespace KooRemapper;

// ─────────────────────────────────────────────────────────────────────────────
// Config
// ─────────────────────────────────────────────────────────────────────────────
namespace {

struct Cfg {
    std::vector<std::string> warnings;   // 읽다 본 모르는 키(D12 — 경고 한 줄씩 · rc 그대로)
    std::string model;
    std::string output;
    int pid = -1;
    // 새 노드·요소 번호의 바닥 — 인클루드 닫힘에 이미 쓰인 최대값(YAML 키가 아니다, 진입점이 채운다)
    int idFloorNode = 0;
    int idFloorElem = 0;

    // element size
    double lcTarget = 1.0;
    double lcMin    = -1.0;   // -1 = auto-derive
    double lcMax    = -1.0;   // -1 = lcTarget * 2

    // min_dt based lc_min
    double minDt   = -1.0;
    double density = -1.0;
    double E       = -1.0;
    double nu      = -1.0;

    // thin solid
    int minLayersThin = 2;

    // adaptive size field (MathEval distance-to-bbox-corners, no embedded Points)
    bool   adaptive        = true;  // fine mesh near 90° corners via MathEval field
    double decayFactor     = 8.0;   // distMax = lcMin * decayFactor

    // boundary node handling
    std::string boundaryNodes = "free"; // free | fixed | snap
    double snapTolerance = 0.001;

    // gmsh options
    std::string algorithm   = "hxt"; // hxt | frontal3d | del3d
    bool optimizeNetgen     = true;
    int  optimizePasses     = 3;     // extra OptimizeMesh "Netgen" calls after Mesh 3
    // gmsh 한 번 부를 때의 상한(2026-12-03 · B9) — 벽시계 초 · 로그(gmsh 의 stdout+stderr) MB. 넘으면 gmsh 프로세스 그룹을 죽이고 rc 1.
    // 예전엔 상한이 없어 퇴화한 면에서 gmsh 가 7 분을 돌며 로그 2.7 GB 를 썼다(3차 1판 5-3)
    double gmshTimeoutS     = 900.0;
    double gmshLogMaxMb     = 64.0;

    // surface pre-processing before Gmsh
    int  refineSurface  = -1;  // -1 = auto (from lc_min); 0 = off; N = N levels
    int  smoothSurface  = 0;   // Laplacian steps on feature-edge vertices (0 = off)

    // quality report after remesh
    bool   qualityCheck = true;
    double warnMinJac   = 0.15;

    // preview — gmsh 를 돌리지 않고, 다시 짜면 지워질 절점을 가리키는 카드를 미리 짚는다(2026-10-16 · StepForge Q11 —
    // 별도 사전 조회 op 대신 이 옵션으로 짓기로 했다. 이름이 겹칠 일이 없다)
    bool   preview       = false;

    // Polish: post-remesh bad-patch iteration
    bool   polish        = false; // off by default (experimental)
    double polishJac     = 0.10;  // re-mesh patches with Jac < this
    int    polishMaxIter = 2;
};

// ─── YAML helpers ─────────────────────────────────────────────────────────────

static std::string mf_trim(std::string s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    size_t b = s.find_last_not_of(" \t\r\n");
    return (a == std::string::npos) ? "" : s.substr(a, b - a + 1);
}
// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
static std::string mf_stripQ(std::string s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}

static bool readConfig(const std::string& path, Cfg& cfg, std::string& err) {
    KooRemapper::YamlIn f(path);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { if (f.error().empty()) err = "Cannot open " + path; else err = f.error(); return false; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    // gmsh 상한 두 키(B9) — 0 보다 큰 수만 받는다(소수 가능). 수가 아니거나 0 이하면 그 키를 대고 멈춘다
    std::string limitErr;
    auto limitNum = [&](const std::string& k, const std::string& v, double& out) {
        char* end = nullptr;
        const double d = std::strtod(v.c_str(), &end);
        if (v.empty() || end == v.c_str() || *end != '\0' || !std::isfinite(d) || d <= 0.0) {
            if (limitErr.empty()) limitErr = k + " 는 0 보다 큰 수다: '" + v + "'";
            return;
        }
        out = d;
    };

    std::string line, section;
    int secIndent = -1;
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로 — 구역 머리 다섯 아래는 구역과 무관하게 같은 표). 경고 한 줄 · rc 그대로
    //   attractor_ratio · attractor_min_jac 는 옛 키(읽지 않는다 — 아래 주석)라 아는 키로 둔다
    KooRemapper::YamlKeyGuard topG("meshfix", {"model", "output", "pid", "lc_target", "lc_min", "lc_max", "min_dt", "density", "E",
        "nu", "min_layers_thin", "adaptive", "decay_factor", "boundary_nodes", "snap_tolerance", "algorithm", "optimize_netgen",
        "optimize_passes", "gmsh_timeout_s", "gmsh_log_max_mb", "quality_check", "warn_min_jac", "refine_surface",
        "smooth_surface", "polish", "preview", "polish_jac", "polish_max_iter", "material", "gmsh", "boundary", "quality",
        "attractor_ratio", "attractor_min_jac"});
    KooRemapper::YamlKeyGuard secG("meshfix", {"min_dt", "density", "E", "nu", "min_layers_thin", "decay_factor", "nodes",
        "snap_tolerance", "algorithm", "optimize_netgen", "optimize_passes", "gmsh_timeout_s", "gmsh_log_max_mb", "warn_min_jac",
        "refine_surface", "smooth_surface", "polish", "polish_jac", "polish_max_iter", "attractor_ratio", "attractor_min_jac"});
    while (std::getline(f, line)) {
        // 예전엔 줄 전체를 첫 '#' 에서 잘라 'output: "mf # x.k"' 가 '"mf' 로 남았다(따옴표가 짝이 안 맞아 gmsh 가 멈춤)
        size_t h = line.find_first_not_of(" \t\r\n");
        if (h == std::string::npos || line[h] == '#') continue;

        int indent = 0;
        while (indent < (int)line.size() && (line[indent]==' '||line[indent]=='\t')) ++indent;
        std::string body = mf_trim(line);
        size_t col = body.find(':');
        if (col == std::string::npos) continue;
        std::string key = mf_trim(body.substr(0, col));
        std::string val = mf_stripQ(mf_trim(KooRemapper::yamlStripComment(body.substr(col + 1))));

        if (indent == 0) { section.clear(); secIndent = -1; }
        else if (secIndent >= 0 && indent <= secIndent) { section.clear(); secIndent = -1; }

        auto trySection = [&](const std::string& k) {
            if (key == k && val.empty() && indent == 0) {
                section = k; secIndent = 0; return true;
            }
            return false;
        };

        // D12 — 모르는 키는 경고 한 줄(맨 위 · 구역 안)
        if (indent == 0) { if (auto m = topG.check(key); !m.empty()) cfg.warnings.push_back(m); }
        else if (!section.empty()) { if (auto m = secG.check(key, section + " 아래"); !m.empty()) cfg.warnings.push_back(m); }

        // 수 칸은 값 전체가 수일 때만 받는다(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔 std::stoi · std::stod 가
        //   앞머리 수만 읽었고(「1,5」 → 1 · rc 0) 수가 아니면 「Unhandled error: stoi」 였다
        // top-level
        if (indent == 0) {
            if (key=="model")          { cfg.model   = val; continue; }
            if (key=="output")         { cfg.output  = val; continue; }
            if (key=="pid")            { cfg.pid     = KooRemapper::yamlInt("pid", val); continue; }
            if (key=="lc_target")      { cfg.lcTarget= KooRemapper::yamlReal("lc_target", val); continue; }
            if (key=="lc_min")         { cfg.lcMin   = KooRemapper::yamlReal("lc_min", val); continue; }
            if (key=="lc_max")         { cfg.lcMax   = KooRemapper::yamlReal("lc_max", val); continue; }
            if (key=="min_dt")         { cfg.minDt   = KooRemapper::yamlReal("min_dt", val); continue; }
            if (key=="density")        { cfg.density = KooRemapper::yamlReal("density", val); continue; }
            if (key=="E")              { cfg.E       = KooRemapper::yamlReal("E", val); continue; }
            if (key=="nu")             { cfg.nu      = KooRemapper::yamlReal("nu", val); continue; }
            if (key=="min_layers_thin"){ cfg.minLayersThin = KooRemapper::yamlInt("min_layers_thin", val); continue; }
            if (key=="adaptive"&&!val.empty()){ cfg.adaptive = KooRemapper::yamlBool(key, val, cfg.adaptive); continue; }
            // attractor_ratio / attractor_min_jac: legacy, ignored (MathEval field now)
            if (key=="decay_factor")       { cfg.decayFactor = KooRemapper::yamlReal("decay_factor", val); continue; }
            if (key=="boundary_nodes") { cfg.boundaryNodes = val; continue; }
            if (key=="snap_tolerance") { cfg.snapTolerance = KooRemapper::yamlReal("snap_tolerance", val); continue; }
            if (key=="algorithm")      { cfg.algorithm = val; continue; }
            if (key=="optimize_netgen"){ cfg.optimizeNetgen  = KooRemapper::yamlBool(key, val, cfg.optimizeNetgen); continue; }
            if (key=="optimize_passes"){ cfg.optimizePasses  = KooRemapper::yamlInt("optimize_passes", val); continue; }
            if (key=="gmsh_timeout_s") { limitNum(key, val, cfg.gmshTimeoutS); continue; }
            if (key=="gmsh_log_max_mb"){ limitNum(key, val, cfg.gmshLogMaxMb); continue; }
            if (key=="quality_check")  { cfg.qualityCheck    = KooRemapper::yamlBool(key, val, cfg.qualityCheck); continue; }
            if (key=="warn_min_jac")   { cfg.warnMinJac      = KooRemapper::yamlReal("warn_min_jac", val); continue; }
            if (key=="refine_surface") { cfg.refineSurface   = (val=="auto")?-1:KooRemapper::yamlInt("refine_surface", val); continue; }
            if (key=="smooth_surface") { cfg.smoothSurface   = KooRemapper::yamlInt("smooth_surface", val); continue; }
            if (key=="decay_factor")   { cfg.decayFactor     = KooRemapper::yamlReal("decay_factor", val); continue; }
            if (key=="polish")         { cfg.polish          = KooRemapper::yamlBool(key, val, cfg.polish); continue; }
            if (key=="preview")        { cfg.preview         = KooRemapper::yamlBool(key, val, cfg.preview); continue; }
            if (key=="polish_jac")     { cfg.polishJac       = KooRemapper::yamlReal("polish_jac", val); continue; }
            if (key=="polish_max_iter"){ cfg.polishMaxIter   = KooRemapper::yamlInt("polish_max_iter", val); continue; }
            // section headers (val empty)
            if (trySection("material")) continue;
            if (trySection("adaptive")) continue;
            if (trySection("gmsh"))     continue;
            if (trySection("boundary")) continue;
            if (trySection("quality"))  continue;
        } else if (!section.empty()) {
            if (key=="min_dt")         cfg.minDt   = KooRemapper::yamlReal("min_dt", val);
            if (key=="density")        cfg.density = KooRemapper::yamlReal("density", val);
            if (key=="E")              cfg.E       = KooRemapper::yamlReal("E", val);
            if (key=="nu")             cfg.nu      = KooRemapper::yamlReal("nu", val);
            if (key=="min_layers_thin")cfg.minLayersThin = KooRemapper::yamlInt("min_layers_thin", val);
            if (key=="decay_factor")       cfg.decayFactor = KooRemapper::yamlReal("decay_factor", val);
            if (key=="nodes")          cfg.boundaryNodes = val;
            if (key=="snap_tolerance") cfg.snapTolerance = KooRemapper::yamlReal("snap_tolerance", val);
            if (key=="algorithm")      cfg.algorithm      = val;
            if (key=="optimize_netgen")cfg.optimizeNetgen = KooRemapper::yamlBool(key, val, cfg.optimizeNetgen);
            if (key=="optimize_passes")cfg.optimizePasses = KooRemapper::yamlInt("optimize_passes", val);
            if (key=="gmsh_timeout_s") limitNum(key, val, cfg.gmshTimeoutS);
            if (key=="gmsh_log_max_mb")limitNum(key, val, cfg.gmshLogMaxMb);
            if (key=="warn_min_jac")   cfg.warnMinJac     = KooRemapper::yamlReal("warn_min_jac", val);
            if (key=="refine_surface") cfg.refineSurface  = (val=="auto")?-1:KooRemapper::yamlInt("refine_surface", val);
            if (key=="smooth_surface") cfg.smoothSurface  = KooRemapper::yamlInt("smooth_surface", val);
            if (key=="decay_factor")   cfg.decayFactor    = KooRemapper::yamlReal("decay_factor", val);
            if (key=="polish")         cfg.polish         = KooRemapper::yamlBool(key, val, cfg.polish);
            if (key=="polish_jac")     cfg.polishJac      = KooRemapper::yamlReal("polish_jac", val);
            if (key=="polish_max_iter")cfg.polishMaxIter  = KooRemapper::yamlInt("polish_max_iter", val);
        }
    }
    if (!limitErr.empty())  { err = limitErr; return false; }
    if (cfg.model.empty())  { err = "Missing 'model'";  return false; }
    if (cfg.output.empty()) { err = "Missing 'output'"; return false; }
    if (cfg.pid < 0)        { err = "Missing 'pid'";    return false; }
    // 예전엔 모르는 값을 algoCode() 가 조용히 hxt(10)로 삼켰다
    if (cfg.algorithm != "hxt" && cfg.algorithm != "frontal3d" && cfg.algorithm != "del3d") {
        err = "unsupported algorithm '" + cfg.algorithm + "' (allowed: hxt, frontal3d, del3d)";
        return false;
    }
    return true;
}

// ─────────────────────────────────────────────────────────────────────────────
// Gmsh detection
// ─────────────────────────────────────────────────────────────────────────────

// 탐색이 거절한 후보들(사람이 읽을 이유와 함께). 못 찾았을 때 메시지에 싣는다.
static std::vector<std::string> g_gmshRejected;

// 아래 둘은 이 파일 뒤쪽(shQuote 곁)에 정의돼 있다 — 탐색이 그것을 쓰므로 여기서 미리 알린다.
static std::string shQuote(const std::string& p);
static bool gmshResponds(const std::string& path, std::string* version);

static std::string findGmshExe(std::string* versionOut = nullptr) {
    g_gmshRejected.clear();
    auto accept = [&](const std::string& p) -> bool {
        std::string ver;
        if (gmshResponds(p, &ver)) { if (versionOut) *versionOut = ver; return true; }
        g_gmshRejected.push_back(p + " (--version 이 실패했다 — gmsh 가 아니거나 망가졌다)");
        return false;
    };

    // 0. 직접 지정 (KOOREMAPPER_GMSH=/path/to/gmsh)
    //
    // ⚠ **명시 지정은 검증하지 않는다.** `--version` 을 돌려 보는 것은 탐색이 **우리 마음대로**
    // 고른 후보에만 정당하다. 사람이 지목한 명령을 시험 삼아 돌리면 부작용이 난다 — 실제로
    // 났다. 회귀 시험이 `KOOREMAPPER_GMSH` 에 gmsh **래퍼 스크립트**를 주는데, 그 래퍼는
    // `cp "$1" saved.geo` 를 먼저 한다. `--version` 을 주면 `cp --version` 이 돌아
    // `cp (GNU coreutils) 8.32` 를 내고, 그것을 gmsh 가 아니라고 거절해 멀쩡한 설정이 막혔다.
    //
    // 지목한 것이 망가졌다면 실행할 때 실패하고 그 경로가 메시지에 찍힌다 — 그것으로 충분하다.
    if (const char* env = std::getenv("KOOREMAPPER_GMSH")) {
        if (*env) {
            if (!fs::is_regular_file(env)) {
                g_gmshRejected.push_back(std::string(env) + " (KOOREMAPPER_GMSH 인데 파일이 없다)");
                return "";
            }
            return env;
        }
    }

    fs::path execDir;
#ifdef _WIN32
    char buf[4096] = {};
    DWORD n = GetModuleFileNameA(nullptr, buf, sizeof(buf));
    if (n > 0) execDir = fs::path(std::string(buf)).parent_path();
    const char* exeName = "gmsh.exe";
#else
    char buf[4096] = {};
    ssize_t n = readlink("/proc/self/exe", buf, sizeof(buf));
    if (n > 0) execDir = fs::path(std::string(buf, (size_t)n)).parent_path();
    // 리눅스 실행 파일은 확장자가 없다 (예전엔 여기서도 gmsh.exe 만 찾아 meshfix 가 리눅스에서 동작하지 않았다)
    const char* exeName = "gmsh";
#endif
    if (execDir.empty()) execDir = ".";
    // 바이너리 옆 번들은 리눅스에서도 gmsh.exe 이름으로 둔다(플랫폼 bin/gmsh/gmsh.exe, setup-gmsh.sh·Drive 아티팩트).
    // gmsh 만 찾으면 그 배치의 api 컨테이너에서 meshfix 가 'Gmsh not found' 로 실패했다.
#ifdef _WIN32
    const std::vector<std::string> bundledNames = {"gmsh.exe"};
#else
    const std::vector<std::string> bundledNames = {"gmsh", "gmsh.exe"};
#endif

    // 1. simple: execDir/gmsh/<exe>
    for (const auto& name : bundledNames) {
        auto p = execDir / "gmsh" / name;
        if (fs::is_regular_file(p) && accept(p.string())) return p.string();
    }
    // 2. versioned dir: execDir/gmsh-*/<exe> 또는 execDir/gmsh-*/bin/<exe> (배포 tar 구조)
    std::error_code ec;
    for (auto& entry : fs::directory_iterator(execDir, ec)) {
        if (!entry.is_directory()) continue;
        std::string name = entry.path().filename().string();
        if (name.rfind("gmsh", 0) == 0) {
            for (const auto& exe : bundledNames) {
                for (auto p : {entry.path() / exe, entry.path() / "bin" / exe}) {
                    if (fs::is_regular_file(p) && accept(p.string())) return p.string();
                }
            }
        }
    }
#ifndef _WIN32
    // 3. PATH
    if (const char* pathEnv = std::getenv("PATH")) {
        std::string paths(pathEnv);
        size_t start = 0;
        while (start <= paths.size()) {
            size_t end = paths.find(':', start);
            if (end == std::string::npos) end = paths.size();
            std::string dir = paths.substr(start, end - start);
            if (!dir.empty()) {
                fs::path p = fs::path(dir) / exeName;
                if (fs::is_regular_file(p) && access(p.c_str(), X_OK) == 0 && accept(p.string()))
                    return p.string();
            }
            start = end + 1;
        }
    }
    // 4. 표준 설치 위치 /opt/gmsh-*/bin/gmsh (SmartTwinPreprocessor SIF)
    for (auto& entry : fs::directory_iterator("/opt", ec)) {
        std::string name = entry.path().filename().string();
        if (entry.is_directory() && name.rfind("gmsh", 0) == 0) {
            fs::path p = entry.path() / "bin" / exeName;
            if (fs::is_regular_file(p) && accept(p.string())) return p.string();
        }
    }
#endif
    return "";
}

// ─────────────────────────────────────────────────────────────────────────────
// TET4 geometry helpers
// ─────────────────────────────────────────────────────────────────────────────

// TET4 stored as degenerate HEX8: nodeIds[3..7] all = nodeIds[3]
static bool isTet4(const Element& e) {
    return e.type == ElementType::TET4 ||
           (e.type == ElementType::HEX8 &&
            e.nodeIds[3] == e.nodeIds[4] &&
            e.nodeIds[4] == e.nodeIds[5] &&
            e.nodeIds[5] == e.nodeIds[6] &&
            e.nodeIds[6] == e.nodeIds[7]);
}

static void getTet(const Element& e, int out[4]) {
    out[0]=e.nodeIds[0]; out[1]=e.nodeIds[1];
    out[2]=e.nodeIds[2]; out[3]=e.nodeIds[3];
}

// TET4: 4 faces × 3 nodes each (outward-normal winding for positive-volume TET4).
// For V = det([n1-n0, n2-n0, n3-n0]) > 0:
//   face opp n3 → {0,2,1} (reversed from {0,1,2} which points inward toward n3)
//   face opp n2 → {0,1,3} (outward away from n2)
//   face opp n0 → {1,2,3} (outward away from n0)
//   face opp n1 → {0,3,2} (reversed from {0,2,3} which points inward toward n1)
static const int TF[4][3] = {{0,2,1},{0,1,3},{1,2,3},{0,3,2}};
// TET4: 6 edges × 2 nodes each
static const int TE[6][2] = {{0,1},{0,2},{0,3},{1,2},{1,3},{2,3}};

static double dist2(const Node& a, const Node& b) {
    double dx=a.position.x-b.position.x, dy=a.position.y-b.position.y, dz=a.position.z-b.position.z;
    return dx*dx+dy*dy+dz*dz;
}
static double edgeLen(const Node& a, const Node& b) { return std::sqrt(dist2(a,b)); }

static double tetScaledJac(const Mesh& mesh, const Element& e) {
    int t[4]; getTet(e, t);
    const Node* n[4];
    for (int i=0;i<4;++i) { n[i]=mesh.getNode(t[i]); if(!n[i]) return 0.0; }
    // volume via triple product
    double v1x=n[1]->position.x-n[0]->position.x, v1y=n[1]->position.y-n[0]->position.y, v1z=n[1]->position.z-n[0]->position.z;
    double v2x=n[2]->position.x-n[0]->position.x, v2y=n[2]->position.y-n[0]->position.y, v2z=n[2]->position.z-n[0]->position.z;
    double v3x=n[3]->position.x-n[0]->position.x, v3y=n[3]->position.y-n[0]->position.y, v3z=n[3]->position.z-n[0]->position.z;
    double vol=(v1x*(v2y*v3z-v2z*v3y)-v1y*(v2x*v3z-v2z*v3x)+v1z*(v2x*v3y-v2y*v3x))/6.0;
    if (vol <= 0.0) return vol;
    double maxE=0;
    for (int ei=0;ei<6;++ei) maxE=std::max(maxE, edgeLen(*n[TE[ei][0]], *n[TE[ei][1]]));
    return (maxE>1e-15) ? 6.0*vol/(maxE*maxE*maxE)*std::sqrt(2.0) : 0.0;
}

// ─────────────────────────────────────────────────────────────────────────────
// Mesh Analysis → lc_min + attractors
// ─────────────────────────────────────────────────────────────────────────────

struct AnalysisResult {
    double lcMinEff;       // absolute element size floor (CharacteristicLengthMin)
    double lcMinField;     // size floor for distance-field SizeMin; ≥ lcMinEff
                           // raised to thinDim/layers when thin solid detected,
                           // so the MathEval zone doesn't fill the thin dimension
    double lcMaxEff;
    double edgeMin, edgeAvg, edgeMax;
    double thinDim;        // >0 if thin solid detected
    int    nodeCount, elemCount, badElemCount;
    double bMin[3], bMax[3]; // bbox — used for MathEval distance field
    int    autoRefineSurface; // computed levels for refine_surface:-1 (auto)
    bool   geomThin;          // min_bbox < avg_bbox*0.3 → skip Mesh 2 / 8-corner field
    bool   thinFieldOk;      // geomThin AND edgeAvg > lcTarget*1.3 → emit 4-corner field
};

static AnalysisResult analyzePart(const Mesh& mesh, int pid, const Cfg& cfg) {
    AnalysisResult ar{};
    ar.thinDim = -1; ar.autoRefineSurface = 0; ar.geomThin = false; ar.thinFieldOk = false;

    std::vector<const Element*> elems;
    for (auto& [eid,e] : mesh.elements)
        if (e.partId==pid && isTet4(e)) elems.push_back(&e);
    ar.elemCount = (int)elems.size();

    std::set<int> nids;
    for (auto* e : elems) { int t[4]; getTet(*e,t); for(int i=0;i<4;++i) nids.insert(t[i]); }
    ar.nodeCount = (int)nids.size();

    // BBox
    for(int i=0;i<3;++i){ar.bMin[i]=1e30;ar.bMax[i]=-1e30;}
    for (int nid : nids) {
        const Node* n = mesh.getNode(nid); if(!n) continue;
        ar.bMin[0]=std::min(ar.bMin[0],n->position.x); ar.bMax[0]=std::max(ar.bMax[0],n->position.x);
        ar.bMin[1]=std::min(ar.bMin[1],n->position.y); ar.bMax[1]=std::max(ar.bMax[1],n->position.y);
        ar.bMin[2]=std::min(ar.bMin[2],n->position.z); ar.bMax[2]=std::max(ar.bMax[2],n->position.z);
    }
    double dims[3]={ar.bMax[0]-ar.bMin[0], ar.bMax[1]-ar.bMin[1], ar.bMax[2]-ar.bMin[2]};
    double minDim = *std::min_element(dims, dims+3);

    // Edge stats + bad-Jac count
    double eMin=1e30, eMax=0, eSum=0; int eCnt=0;
    for (auto* e : elems) {
        int t[4]; getTet(*e,t);
        const Node* n[4]; bool ok=true;
        for (int i=0;i<4;++i) { n[i]=mesh.getNode(t[i]); if(!n[i]) { ok=false; break; } }
        if (!ok) continue;
        for (int ei=0;ei<6;++ei) {
            double l = edgeLen(*n[TE[ei][0]], *n[TE[ei][1]]);
            eMin=std::min(eMin,l); eMax=std::max(eMax,l); eSum+=l; eCnt++;
        }
        if (tetScaledJac(mesh, *e) < 0.15) ++ar.badElemCount;
    }
    ar.edgeMin = eCnt>0 ? eMin : cfg.lcTarget;
    ar.edgeAvg = eCnt>0 ? eSum/eCnt : cfg.lcTarget;
    ar.edgeMax = eCnt>0 ? eMax : cfg.lcTarget;

    // lc_min: from dt_min/material, or explicit, or auto-cap at 20% of lc_target
    double lcMin = cfg.lcMin;
    if (lcMin < 0 && cfg.minDt>0 && cfg.E>0 && cfg.nu>0 && cfg.density>0) {
        double cd = std::sqrt(cfg.E*(1-cfg.nu)/(cfg.density*(1+cfg.nu)*(1-2*cfg.nu)));
        lcMin = cfg.minDt * cd;
    }
    if (lcMin < 0) lcMin = std::min(ar.edgeMin * 0.8, cfg.lcTarget * 0.2);

    // thin solid override
    double lcThin = -1;
    if (minDim > 0 && minDim < cfg.lcTarget * 0.6) {
        ar.thinDim = minDim;
        lcThin = minDim / std::max(cfg.minLayersThin, 1);
        lcMin = std::min(lcMin, lcThin);
    }
    ar.lcMinEff = lcMin;
    // Detect geometrically thin parts (min_bbox < avg_bbox * 0.3).
    // Mesh 2 is skipped for thin solids (re-meshing the fine surface creates
    // too many tiny elements through the thin dimension).
    {
        double bd[3]={ar.bMax[0]-ar.bMin[0], ar.bMax[1]-ar.bMin[1], ar.bMax[2]-ar.bMin[2]};
        double bdMin=*std::min_element(bd,bd+3), bdAvg=(bd[0]+bd[1]+bd[2])/3.0;
        ar.geomThin = (bdAvg > 0 && bdMin < bdAvg * 0.3);
    }
    // lcMinField for the MathEval distance field SizeMin.
    // For thin solids: raise to minBboxDim/minLayersThin regardless of lc_target.
    // This is geometry-based (not lc_target-based) so it works even when the
    // user sets a large lc_target for a fine mesh.  Effect: the fine zone near
    // corners matches exactly the layer-count constraint through the thin dim,
    // preventing the field from flooding the whole thin dimension.
    ar.lcMinField = lcMin;
    if (ar.geomThin) {
        double bd[3]={ar.bMax[0]-ar.bMin[0], ar.bMax[1]-ar.bMin[1], ar.bMax[2]-ar.bMin[2]};
        double minBboxDim = *std::min_element(bd, bd+3);
        double lcThinGeom = minBboxDim / std::max(cfg.minLayersThin, 1);
        ar.lcMinField = std::max(lcMin, lcThinGeom);
    } else if (lcThin > 0) {
        ar.lcMinField = std::max(lcMin, lcThin);
    }

    // thinFieldOk: computed AFTER lcMinField so the comparison is valid.
    ar.thinFieldOk = ar.geomThin
                  && (ar.edgeAvg > cfg.lcTarget * 1.3)
                  && (cfg.lcTarget > ar.lcMinField);

    // lc_max: CharacteristicLengthMax hard ceiling.
    // When adaptive=true, Field[3]=MathEval("lc_target") and Field[4]=Min(2,3)
    // already cap interior elements at lc_target via the background field.
    // CharacteristicLengthMax can stay at 2×target to give Gmsh layout freedom.
    ar.lcMaxEff = (cfg.lcMax > 0) ? cfg.lcMax : cfg.lcTarget * 2.0;

    // Auto refine_surface: disabled when Mesh 2 is active (!geomThin) because
    // Gmsh re-meshes the surface itself via the size field — STL pre-refinement
    // only changes ClassifySurfaces input and can hurt quality.
    // When geomThin (Mesh 2 skipped): 1 level if surface >> lc_target.
    if (cfg.refineSurface < 0) {
        if (ar.geomThin) {
            double halfAvg = ar.edgeAvg * 0.5;
            if (ar.edgeAvg > cfg.lcTarget * 1.5 && halfAvg > cfg.lcTarget * 0.4)
                ar.autoRefineSurface = 1;
        }
        // else: Mesh 2 handles corner refinement → no STL pre-refine needed
    }
    return ar;
}

// ─────────────────────────────────────────────────────────────────────────────
// STL extraction (boundary faces of TET4 in target PID)
// ─────────────────────────────────────────────────────────────────────────────

static bool extractSTL(const Mesh& mesh, int pid,
                        const std::string& stlPath, std::string& err,
                        int* facesOut = nullptr) {
    using FaceKey = std::array<int,3>;
    std::map<FaceKey, std::pair<int, std::array<int,3>>> fc; // sorted_key → {count, winding}

    for (auto& [eid,e] : mesh.elements) {
        if (e.partId!=pid || !isTet4(e)) continue;
        int t[4]; getTet(e,t);
        for (int fi=0;fi<4;++fi) {
            int n0=t[TF[fi][0]], n1=t[TF[fi][1]], n2=t[TF[fi][2]];
            FaceKey key={n0,n1,n2}; std::sort(key.begin(),key.end());
            auto& entry = fc[key];
            entry.first++;
            if (entry.first==1) entry.second={n0,n1,n2};
        }
    }

    std::vector<std::array<int,3>> bndFaces;
    for (auto& [key,val] : fc)
        if (val.first==1) bndFaces.push_back(val.second);

    if (bndFaces.empty()) {
        err = "No boundary faces found for PID " + std::to_string(pid);
        return false;
    }

    // ── Connectivity filter: keep only the largest connected surface component.
    // Isolated tetrahedra produce 4-triangle closed groups that confuse Gmsh's
    // ClassifySurfaces (it loops forever trying to partition them).
    {
        int N = (int)bndFaces.size();
        // edge → adjacent face indices
        std::map<std::pair<int,int>, std::vector<int>> edgeAdj;
        for (int i = 0; i < N; ++i) {
            for (int ei = 0; ei < 3; ++ei) {
                int a = bndFaces[i][ei], b = bndFaces[i][(ei+1)%3];
                edgeAdj[{std::min(a,b), std::max(a,b)}].push_back(i);
            }
        }
        // BFS per component
        std::vector<int> comp(N, -1);
        std::vector<int> compSize;
        for (int start = 0; start < N; ++start) {
            if (comp[start] >= 0) continue;
            int c = (int)compSize.size();
            compSize.push_back(0);
            std::queue<int> q;
            q.push(start); comp[start] = c;
            while (!q.empty()) {
                int fi = q.front(); q.pop();
                compSize[c]++;
                for (int ei = 0; ei < 3; ++ei) {
                    int a = bndFaces[fi][ei], b = bndFaces[fi][(ei+1)%3];
                    auto it = edgeAdj.find({std::min(a,b), std::max(a,b)});
                    if (it == edgeAdj.end()) continue;
                    for (int fj : it->second)
                        if (comp[fj] < 0) { comp[fj] = c; q.push(fj); }
                }
            }
        }
        int largest = (int)(std::max_element(compSize.begin(), compSize.end()) - compSize.begin());
        std::vector<std::array<int,3>> filtered;
        filtered.reserve(compSize[largest]);
        for (int i = 0; i < N; ++i)
            if (comp[i] == largest) filtered.push_back(bndFaces[i]);
        bndFaces = std::move(filtered);
    }

    // ── Ghost face removal for HEX→TET conversion artifacts.
    // Stage 1: non-manifold edge filter (fast, O(n log n)).
    //   For edges shared by > 2 faces, keep the 2 most outward-facing ones.
    // Stage 2: if open edges remain, apply ray-casting parity filter (O(n²))
    //   to identify true outer surface faces from first-principles.
    {
        // Helper: compute per-face score (normal · (face_centroid - mesh_centroid))
        struct FData {
            double cx,cy,cz;   // face centroid
            double nx,ny,nz;   // face normal (unnormalised)
            double v0x,v0y,v0z, e1x,e1y,e1z, e2x,e2y,e2z; // for ray test
            bool valid;
        };

        auto buildFData = [&](const std::vector<std::array<int,3>>& faces,
                               double mcx, double mcy, double mcz) {
            std::vector<FData> fd(faces.size());
            for (int i = 0; i < (int)faces.size(); ++i) {
                const auto& fv = faces[i];
                const Node* n0=mesh.getNode(fv[0]),*n1=mesh.getNode(fv[1]),*n2=mesh.getNode(fv[2]);
                fd[i].valid = n0&&n1&&n2;
                if (!fd[i].valid) continue;
                fd[i].v0x=n0->position.x; fd[i].v0y=n0->position.y; fd[i].v0z=n0->position.z;
                fd[i].e1x=n1->position.x-fd[i].v0x; fd[i].e1y=n1->position.y-fd[i].v0y; fd[i].e1z=n1->position.z-fd[i].v0z;
                fd[i].e2x=n2->position.x-fd[i].v0x; fd[i].e2y=n2->position.y-fd[i].v0y; fd[i].e2z=n2->position.z-fd[i].v0z;
                fd[i].cx=(n0->position.x+n1->position.x+n2->position.x)/3.0;
                fd[i].cy=(n0->position.y+n1->position.y+n2->position.y)/3.0;
                fd[i].cz=(n0->position.z+n1->position.z+n2->position.z)/3.0;
                double ax=fd[i].e1x,ay=fd[i].e1y,az=fd[i].e1z;
                double bx=fd[i].e2x,by=fd[i].e2y,bz=fd[i].e2z;
                fd[i].nx=ay*bz-az*by; fd[i].ny=az*bx-ax*bz; fd[i].nz=ax*by-ay*bx;
                (void)mcx; (void)mcy; (void)mcz;
            }
            return fd;
        };

        // Möller–Trumbore ray-triangle test; returns t if hit, -1 otherwise
        auto rayT = [](double ox,double oy,double oz,
                        double dx,double dy,double dz,
                        const FData& f, double tMax) -> double {
            const double eps=1e-8;
            double hx=dy*f.e2z-dz*f.e2y, hy=dz*f.e2x-dx*f.e2z, hz=dx*f.e2y-dy*f.e2x;
            double a=f.e1x*hx+f.e1y*hy+f.e1z*hz;
            if (std::fabs(a)<eps) return -1.0;
            double inv=1.0/a;
            double sx=ox-f.v0x,sy=oy-f.v0y,sz=oz-f.v0z;
            double u=inv*(sx*hx+sy*hy+sz*hz);
            if (u<-eps||u>1+eps) return -1.0;
            double qx=sy*f.e1z-sz*f.e1y,qy=sz*f.e1x-sx*f.e1z,qz=sx*f.e1y-sy*f.e1x;
            double v=inv*(dx*qx+dy*qy+dz*qz);
            if (v<-eps||u+v>1+eps) return -1.0;
            double t=inv*(f.e2x*qx+f.e2y*qy+f.e2z*qz);
            return (t>eps && t<tMax-eps) ? t : -1.0;
        };
        // Wrapper for Stage 1 (only needs bool)
        auto rayHit = [&rayT](double ox,double oy,double oz,
                               double dx,double dy,double dz,
                               const FData& f, double tMax) -> bool {
            return rayT(ox,oy,oz,dx,dy,dz,f,tMax) > 0;
        };

        // Count open edges using coordinate-based keys (matches what Gmsh/STL see).
        // Node-ID keys can disagree with coordinate keys when ghost faces share
        // coordinates through different node ID paths.
        auto countOpenEdges = [&mesh](const std::vector<std::array<int,3>>& faces) -> int {
            std::map<std::pair<std::string,std::string>,int> ec;
            auto posKey = [&](int nid) -> std::string {
                const Node* nd = mesh.getNode(nid); if(!nd) return "";
                char buf[72];
                std::snprintf(buf, sizeof(buf), "%.6e,%.6e,%.6e",
                    nd->position.x, nd->position.y, nd->position.z);
                return buf;
            };
            for (auto& fv : faces)
                for (int e=0;e<3;++e) {
                    auto ka=posKey(fv[e]), kb=posKey(fv[(e+1)%3]);
                    if(ka.empty()||kb.empty()) continue;
                    if(ka>kb) std::swap(ka,kb);
                    ec[{ka,kb}]++;
                }
            int open=0;
            for (auto& [k,v] : ec) if (v==1) ++open;
            return open;
        };

        // Keep a copy of the original full boundary set for Stage 2 ray-casting.
        // Stage 1 can leave holes (removes faces that bridge non-manifold edges),
        // and a holey surface gives wrong parity counts. The original set has no
        // holes (just non-manifold edges) and is a better ray-casting reference.
        std::vector<std::array<int,3>> origFaces = bndFaces;

        // Compute mesh centroid
        double mcx=0,mcy=0,mcz=0; int vcnt=0;
        std::set<int> seen;
        for (auto& fv : bndFaces)
            for (int ni : fv) if (seen.insert(ni).second)
                if (auto* nd=mesh.getNode(ni)) { mcx+=nd->position.x; mcy+=nd->position.y; mcz+=nd->position.z; vcnt++; }
        if (vcnt>0) { mcx/=vcnt; mcy/=vcnt; mcz/=vcnt; }

        // ── Stage 1: non-manifold edge filter ──────────────────────────────
        {
            int N=(int)bndFaces.size();
            auto fd=buildFData(bndFaces,mcx,mcy,mcz);
            std::vector<double> score(N,0.0);
            for (int i=0;i<N;++i) {
                if(!fd[i].valid) continue;
                score[i]= fd[i].nx*(fd[i].cx-mcx) + fd[i].ny*(fd[i].cy-mcy) + fd[i].nz*(fd[i].cz-mcz);
            }
            std::map<std::pair<int,int>,std::vector<int>> edgeF;
            for (int i=0;i<N;++i)
                for (int e=0;e<3;++e) {
                    int a=bndFaces[i][e],b=bndFaces[i][(e+1)%3];
                    edgeF[{std::min(a,b),std::max(a,b)}].push_back(i);
                }
            std::vector<bool> remove(N,false);
            for (auto& [key,faces]:edgeF) {
                if (faces.size()<=2) continue;
                std::vector<std::pair<double,int>> sv;
                for (int fi:faces) sv.push_back({score[fi],fi});
                std::sort(sv.begin(),sv.end(),[](auto&a,auto&b){return a.first>b.first;});
                for (int i=2;i<(int)sv.size();++i) remove[sv[i].second]=true;
            }
            std::vector<std::array<int,3>> f1;
            f1.reserve(N);
            for (int i=0;i<N;++i) if(!remove[i]) f1.push_back(bndFaces[i]);
            bndFaces=std::move(f1);
        }

        // ── Stage 2: ray-casting parity filter if surface is not closed ─────
        if (countOpenEdges(bndFaces) > 0) {
            // Bounding-box surface-node filter.
            // In HEX→TET meshes, interior "ghost" faces always contain at least
            // one interior node (a node strictly inside the bounding box in all
            // 3 dimensions). True outer-surface faces have ALL nodes on the
            // bounding box (coordinate equals bmin or bmax within tolerance for
            // at least one dimension). This is O(n) and reliable for any mesh
            // whose outer surface aligns with its bounding box (rectangular solids,
            // the most common HEX mesh geometry).
            double bMin[3]={1e30,1e30,1e30}, bMax[3]={-1e30,-1e30,-1e30};
            for (auto& fv:origFaces)
                for (int ni:fv) if(auto* nd=mesh.getNode(ni)){
                    bMin[0]=std::min(bMin[0],nd->position.x); bMax[0]=std::max(bMax[0],nd->position.x);
                    bMin[1]=std::min(bMin[1],nd->position.y); bMax[1]=std::max(bMax[1],nd->position.y);
                    bMin[2]=std::min(bMin[2],nd->position.z); bMax[2]=std::max(bMax[2],nd->position.z);
                }
            double tol = std::max({bMax[0]-bMin[0], bMax[1]-bMin[1], bMax[2]-bMin[2]}) * 1e-5;

            auto onBBSurface = [&](int nid) -> bool {
                const Node* nd=mesh.getNode(nid); if(!nd) return false;
                return std::fabs(nd->position.x-bMin[0])<tol || std::fabs(nd->position.x-bMax[0])<tol ||
                       std::fabs(nd->position.y-bMin[1])<tol || std::fabs(nd->position.y-bMax[1])<tol ||
                       std::fabs(nd->position.z-bMin[2])<tol || std::fabs(nd->position.z-bMax[2])<tol;
            };

            std::vector<std::array<int,3>> f2;
            for (auto& fv : origFaces)
                if (onBBSurface(fv[0]) && onBBSurface(fv[1]) && onBBSurface(fv[2]))
                    f2.push_back(fv);
            bndFaces = std::move(f2);
        }
    }

    // Final manifold check — warn but do not abort; let Gmsh try
    {
        std::map<std::pair<int,int>,int> ec;
        for (auto& fv : bndFaces)
            for (int e=0;e<3;++e) {
                int a=fv[e], b=fv[(e+1)%3];
                ec[{std::min(a,b),std::max(a,b)}]++;
            }
        int openEdges=0;
        for (auto& [k,v]:ec) if(v==1) ++openEdges;
        if (openEdges > 0) {
            // Surface still not fully closed after all filters; Gmsh may fail.
            // This can happen with HEX→TET conversion meshes.
            // We still write the STL and let Gmsh try.
        }
    }

    if (facesOut) *facesOut = (int)bndFaces.size();
    std::ofstream f(stlPath);
    if (!f.is_open()) { err = "Cannot write STL: " + stlPath; return false; }

    f << std::scientific;
    f << "solid part_" << pid << "\n";
    for (auto& face : bndFaces) {
        const Node* n[3];
        bool ok=true;
        for (int i=0;i<3;++i) { n[i]=mesh.getNode(face[i]); if(!n[i]){ok=false;break;} }
        if (!ok) continue;
        double ax=n[1]->position.x-n[0]->position.x, ay=n[1]->position.y-n[0]->position.y, az=n[1]->position.z-n[0]->position.z;
        double bx=n[2]->position.x-n[0]->position.x, by=n[2]->position.y-n[0]->position.y, bz=n[2]->position.z-n[0]->position.z;
        double nx=ay*bz-az*by, ny=az*bx-ax*bz, nz=ax*by-ay*bx;
        double nl=std::sqrt(nx*nx+ny*ny+nz*nz);
        if (nl>1e-15){nx/=nl;ny/=nl;nz/=nl;}
        f << "  facet normal " << nx << " " << ny << " " << nz << "\n";
        f << "    outer loop\n";
        for (int i=0;i<3;++i)
            f << "      vertex " << n[i]->position.x << " " << n[i]->position.y << " " << n[i]->position.z << "\n";
        f << "    endloop\n";
        f << "  endfacet\n";
    }
    f << "endsolid part_" << pid << "\n";
    if (std::string why; !KooRemapper::deck_write::finish(f, stlPath, &why)) { err = "STL 을 쓰다 멈췄다: " + why; return false; }   // L-18
    return true;
}

// ─────────────────────────────────────────────────────────────────────────────
// STL feature-edge Laplacian smoothing
// Moves only vertices that lie on sharp feature edges (dihedral > 40°) toward
// the centroid of their direct neighbours.  Non-feature vertices (flat faces)
// are untouched, preserving planarity.  Effect: 90° corners become slightly
// rounded, removing the strict geometric constraint that caps min Jac at ~0.03.
// ─────────────────────────────────────────────────────────────────────────────

static bool smoothSTLFile(const std::string& path, int steps, std::string& err) {
    static constexpr double FEATURE_ANGLE_DEG = 40.0;
    static constexpr double SMOOTH_ALPHA      = 0.15; // conservative blend; large alpha creates inverted tris

    struct V3 { double x,y,z; };
    auto sub=[](const V3&a,const V3&b)->V3{ return{a.x-b.x,a.y-b.y,a.z-b.z}; };
    auto crs=[](const V3&a,const V3&b)->V3{
        return{a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};
    };
    auto vkey=[](const V3&v){
        char buf[64]; std::snprintf(buf,sizeof(buf),"%.6e,%.6e,%.6e",v.x,v.y,v.z);
        return std::string(buf);
    };

    // 1. Parse STL → unique vertex array + triangle index list
    std::vector<V3> verts;
    std::vector<std::array<int,3>> tris;
    std::map<std::string,int> vidx;
    {
        std::ifstream f(path);
        if (!f.is_open()) { err="Cannot open STL for smoothing: "+path; return false; }
        V3 cur{}; int vi=0; std::string line;
        while (std::getline(f,line)) {
            size_t p=line.find_first_not_of(" \t\r\n"); if(p==std::string::npos) continue;
            if (line.compare(p,6,"vertex")==0) {
                std::istringstream iss(line.substr(p+6));
                iss>>cur.x>>cur.y>>cur.z;
                if (++vi==3) {
                    // push 3 vertices into the index
                    // compute once per triangle, vi is back to 0 after this block
                    // we need to process the 3 vertices that have been filled
                    // (vi goes 1,2,3 so the three vertices are in a rolling buffer)
                    // use a small temp array
                    V3 tv[3]; tv[2]=cur;
                    // re-parse? No — track with a small ring buffer instead.
                    // Actually cur only holds the LAST vertex. Need to redo with ring.
                    vi=0; // will fall through to the ring-buffer approach below
                }
            }
        }
    }
    // Use a ring buffer instead:
    verts.clear(); tris.clear(); vidx.clear();
    {
        std::ifstream f(path);
        if (!f.is_open()) { err="Cannot open STL for smoothing: "+path; return false; }
        V3 ring[3]{}; int vi=0; std::string line;
        while (std::getline(f,line)) {
            size_t p=line.find_first_not_of(" \t\r\n"); if(p==std::string::npos) continue;
            if (line.compare(p,6,"vertex")==0) {
                std::istringstream iss(line.substr(p+6));
                iss>>ring[vi].x>>ring[vi].y>>ring[vi].z;
                if (++vi==3) {
                    std::array<int,3> tri;
                    for (int i=0;i<3;++i) {
                        auto k=vkey(ring[i]);
                        auto it=vidx.find(k);
                        if (it==vidx.end()) {
                            tri[i]=(int)verts.size();
                            vidx[k]=tri[i];
                            verts.push_back(ring[i]);
                        } else { tri[i]=it->second; }
                    }
                    tris.push_back(tri); vi=0;
                }
            }
        }
    }
    if (tris.empty()) { err="STL smoothing: no triangles"; return false; }

    int NV=(int)verts.size(), NT=(int)tris.size();

    // 2. Face normals
    std::vector<V3> fnorm(NT);
    for (int i=0;i<NT;++i) {
        auto n=crs(sub(verts[tris[i][1]],verts[tris[i][0]]),
                   sub(verts[tris[i][2]],verts[tris[i][0]]));
        double l=std::sqrt(n.x*n.x+n.y*n.y+n.z*n.z);
        fnorm[i]=(l>1e-15)?V3{n.x/l,n.y/l,n.z/l}:V3{0,0,1};
    }

    // 3. Edge → face adjacency (vertex-index keyed)
    constexpr double kPiSmth=3.14159265358979323846;
    double cosThresh=std::cos(FEATURE_ANGLE_DEG*kPiSmth/180.0);
    std::map<std::pair<int,int>,std::vector<int>> edgeT;
    for (int i=0;i<NT;++i)
        for (int e=0;e<3;++e) {
            int a=tris[i][e],b=tris[i][(e+1)%3];
            edgeT[{std::min(a,b),std::max(a,b)}].push_back(i);
        }

    // 4. Mark feature vertices
    std::vector<bool> feat(NV,false);
    for (auto&[edge,faces]:edgeT) {
        if (faces.size()!=2) continue;
        auto&n0=fnorm[faces[0]]; auto&n1=fnorm[faces[1]];
        if (n0.x*n1.x+n0.y*n1.y+n0.z*n1.z<cosThresh)
            feat[edge.first]=feat[edge.second]=true;
    }

    // 5. Vertex neighbour lists (deduplicated)
    std::vector<std::vector<int>> nbrs(NV);
    for (int i=0;i<NT;++i)
        for (int e=0;e<3;++e) {
            int a=tris[i][e],b=tris[i][(e+1)%3];
            nbrs[a].push_back(b); nbrs[b].push_back(a);
        }
    for (auto&n:nbrs){std::sort(n.begin(),n.end());n.erase(std::unique(n.begin(),n.end()),n.end());}

    // 6. Laplacian smoothing — feature vertices only
    for (int st=0;st<steps;++st) {
        std::vector<V3> nv=verts;
        for (int v=0;v<NV;++v) {
            if (!feat[v]||nbrs[v].empty()) continue;
            double cx=0,cy=0,cz=0;
            for (int nb:nbrs[v]){cx+=verts[nb].x;cy+=verts[nb].y;cz+=verts[nb].z;}
            int k=(int)nbrs[v].size();
            nv[v].x=(1-SMOOTH_ALPHA)*verts[v].x+SMOOTH_ALPHA*(cx/k);
            nv[v].y=(1-SMOOTH_ALPHA)*verts[v].y+SMOOTH_ALPHA*(cy/k);
            nv[v].z=(1-SMOOTH_ALPHA)*verts[v].z+SMOOTH_ALPHA*(cz/k);
        }
        verts=std::move(nv);
    }

    // 7. Write back ASCII STL
    std::ofstream o(path);
    if (!o.is_open()){err="Cannot write smoothed STL: "+path;return false;}
    o<<std::scientific;
    o<<"solid part\n";
    for (auto&t:tris){
        auto n=crs(sub(verts[t[1]],verts[t[0]]),sub(verts[t[2]],verts[t[0]]));
        double l=std::sqrt(n.x*n.x+n.y*n.y+n.z*n.z);
        if(l>1e-15){n.x/=l;n.y/=l;n.z/=l;}
        o<<"  facet normal "<<n.x<<" "<<n.y<<" "<<n.z<<"\n";
        o<<"    outer loop\n";
        for(int i=0;i<3;++i)
            o<<"      vertex "<<verts[t[i]].x<<" "<<verts[t[i]].y<<" "<<verts[t[i]].z<<"\n";
        o<<"    endloop\n";
        o<<"  endfacet\n";
    }
    o<<"endsolid part\n";
    if (std::string why; !KooRemapper::deck_write::finish(o, path, &why)) { err = "STL 을 쓰다 멈췄다: " + why; return false; }   // L-18
    return true;
}

// ─────────────────────────────────────────────────────────────────────────────
// STL surface subdivision (midpoint, each level → 4× triangles)
// Finer boundary triangles give Gmsh smaller surface elements at corners,
// which lets it fill those regions with higher-quality TET4.
// ─────────────────────────────────────────────────────────────────────────────

// Subdivide only the triangles at sharp geometric features (dihedral angle >
// featureAngleDeg between adjacent triangles). Uniform subdivision forces Gmsh
// to create tiny surface elements everywhere, causing a lc-mismatch with the
// large interior elements → slivers. Feature-only subdivision puts fine triangles
// exactly where quality is poor (corners) while leaving flat faces unchanged.
static bool subdivideSTLFile(const std::string& path, int levels, std::string& err) {
    // Conforming feature-edge bisection:
    // 1) Identify feature edges (dihedral > 40°, same as ClassifySurfaces).
    // 2) Mark per-triangle split mask (which of its 3 edges to bisect).
    // 3) Retriangulate using SHARED midpoints → no T-junctions, stays manifold.
    // 4) Repeat for requested number of levels.
    static constexpr double FEATURE_ANGLE_DEG = 40.0;
    constexpr double kPiSub = 3.14159265358979323846;
    const double cosThresh = std::cos(FEATURE_ANGLE_DEG * kPiSub / 180.0);

    struct V3 { double x,y,z; };
    struct Tri { V3 v[3]; };

    auto vkey = [](const V3& v) {
        char buf[64];
        std::snprintf(buf,sizeof(buf),"%.6e,%.6e,%.6e",v.x,v.y,v.z);
        return std::string(buf);
    };
    auto midV = [](const V3& a,const V3& b)->V3{
        return{(a.x+b.x)*0.5,(a.y+b.y)*0.5,(a.z+b.z)*0.5};
    };
    auto faceN = [](const Tri& t)->V3{
        double ax=t.v[1].x-t.v[0].x,ay=t.v[1].y-t.v[0].y,az=t.v[1].z-t.v[0].z;
        double bx=t.v[2].x-t.v[0].x,by=t.v[2].y-t.v[0].y,bz=t.v[2].z-t.v[0].z;
        double nx=ay*bz-az*by,ny=az*bx-ax*bz,nz=ax*by-ay*bx;
        double nl=std::sqrt(nx*nx+ny*ny+nz*nz);
        return(nl>1e-15)?V3{nx/nl,ny/nl,nz/nl}:V3{0,0,1};
    };

    // Parse ASCII STL
    std::vector<Tri> tris;
    {
        std::ifstream f(path);
        if (!f.is_open()) { err="Cannot open STL for subdivision: "+path; return false; }
        Tri cur; int vi=0; std::string line;
        while(std::getline(f,line)){
            size_t p=line.find_first_not_of(" \t\r\n"); if(p==std::string::npos) continue;
            if(line.compare(p,6,"vertex")==0){
                std::istringstream iss(line.substr(p+6));
                iss>>cur.v[vi].x>>cur.v[vi].y>>cur.v[vi].z;
                if(++vi==3){tris.push_back(cur);vi=0;}
            }
        }
    }
    if(tris.empty()){err="STL subdivision: no triangles";return false;}

    // Each level: detect feature edges, conforming bisect, repeat
    for(int lv=0;lv<levels;++lv){
        int N=(int)tris.size();

        // Compute face normals
        std::vector<V3> normals(N);
        for(int i=0;i<N;++i) normals[i]=faceN(tris[i]);

        // Build edge->(triIdx, localEdge) map using coordinate keys
        std::map<std::pair<std::string,std::string>,std::vector<std::pair<int,int>>> edgeMap;
        for(int i=0;i<N;++i)
            for(int e=0;e<3;++e){
                auto ka=vkey(tris[i].v[e]),kb=vkey(tris[i].v[(e+1)%3]);
                if(ka>kb) std::swap(ka,kb);
                edgeMap[{ka,kb}].push_back({i,e});
            }

        // Mark feature edges; store shared midpoint per canonical edge key
        std::vector<uint8_t> splitMask(N,0); // bit k = split edge k of triangle i
        std::map<std::pair<std::string,std::string>,V3> edgeMid;

        for(auto&[key,flist]:edgeMap){
            if(flist.size()!=2) continue; // boundary edges left untouched
            int fi0=flist[0].first,fi1=flist[1].first;
            int e0=flist[0].second,e1=flist[1].second;
            V3&n0=normals[fi0]; V3&n1=normals[fi1];
            if(n0.x*n1.x+n0.y*n1.y+n0.z*n1.z<cosThresh){
                splitMask[fi0]|=(uint8_t)(1u<<e0);
                splitMask[fi1]|=(uint8_t)(1u<<e1);
                if(!edgeMid.count(key))
                    edgeMid[key]=midV(tris[fi0].v[e0],tris[fi0].v[(e0+1)%3]);
            }
        }

        // Retriangulate each triangle according to its split mask.
        // Edges: 0=v0-v1, 1=v1-v2, 2=v2-v0.  Mx = midpoint of edge x.
        // All patterns maintain CCW winding of original triangle.
        std::vector<Tri> next; next.reserve(N*2);
        for(int i=0;i<N;++i){
            uint8_t m=splitMask[i];
            if(!m){next.push_back(tris[i]);continue;}

            auto getM=[&](int e)->V3{
                auto ka=vkey(tris[i].v[e]),kb=vkey(tris[i].v[(e+1)%3]);
                if(ka>kb) std::swap(ka,kb);
                return edgeMid.at({ka,kb});
            };
            const V3 v0=tris[i].v[0],v1=tris[i].v[1],v2=tris[i].v[2];
            V3 M0{},M1{},M2{};
            if(m&1) M0=getM(0);
            if(m&2) M1=getM(1);
            if(m&4) M2=getM(2);

            switch(m){
            case 1: next.push_back({v0,M0,v2}); next.push_back({M0,v1,v2}); break;
            case 2: next.push_back({v0,v1,M1}); next.push_back({v0,M1,v2}); break;
            case 4: next.push_back({v0,v1,M2}); next.push_back({v1,v2,M2}); break;
            case 3: next.push_back({v0,M0,v2}); next.push_back({M0,v1,M1}); next.push_back({M0,M1,v2}); break;
            case 5: next.push_back({v0,M0,M2}); next.push_back({M0,v1,v2}); next.push_back({M0,v2,M2}); break;
            case 6: next.push_back({v0,v1,M1}); next.push_back({v0,M1,M2}); next.push_back({M1,v2,M2}); break;
            case 7: next.push_back({v0,M0,M2}); next.push_back({M0,v1,M1}); next.push_back({v2,M2,M1}); next.push_back({M0,M1,M2}); break;
            default: next.push_back(tris[i]);
            }
        }
        tris=std::move(next);
    }

    // Write back ASCII STL
    std::ofstream o(path);
    if(!o.is_open()){err="Cannot write subdivided STL: "+path;return false;}
    o<<std::scientific;
    o<<"solid part\n";
    for(auto&t:tris){
        double ax=t.v[1].x-t.v[0].x,ay=t.v[1].y-t.v[0].y,az=t.v[1].z-t.v[0].z;
        double bx=t.v[2].x-t.v[0].x,by=t.v[2].y-t.v[0].y,bz=t.v[2].z-t.v[0].z;
        double nx=ay*bz-az*by,ny=az*bx-ax*bz,nz=ax*by-ay*bx;
        double nl=std::sqrt(nx*nx+ny*ny+nz*nz);
        if(nl>1e-15){nx/=nl;ny/=nl;nz/=nl;}
        o<<"  facet normal "<<nx<<" "<<ny<<" "<<nz<<"\n";
        o<<"    outer loop\n";
        for(int i=0;i<3;++i)
            o<<"      vertex "<<t.v[i].x<<" "<<t.v[i].y<<" "<<t.v[i].z<<"\n";
        o<<"    endloop\n";
        o<<"  endfacet\n";
    }
    o<<"endsolid part\n";
    if (std::string why; !KooRemapper::deck_write::finish(o, path, &why)) { err = "STL 을 쓰다 멈췄다: " + why; return false; }   // L-18
    return true;
}

// ─────────────────────────────────────────────────────────────────────────────
// Gmsh .geo script
// ─────────────────────────────────────────────────────────────────────────────

// MathEval 식의 '(x - 코너좌표)' — 음수 코너는 부호를 더하기로 뒤집는다.
// 예전엔 (y--1.000000e+01) 처럼 빼기 두 번이 나와 gmsh 가 'invalid matheval expression' 으로
// 크기장(Field[1])을 통째로 버렸다(frontal3d 는 TET4 를 하나도 못 만들었다).
static std::string mf_axisMinus(const char* axis, double c) {
    std::ostringstream s; s << std::scientific;
    s << "(" << axis << (c < 0 ? "+" : "-") << std::fabs(c) << ")";
    return s.str();
}

static int algoCode(const std::string& a) {
    if (a=="del3d")     return 1;
    if (a=="frontal3d") return 4;
    return 10; // hxt
}

// Forward-slashify path for geo string literals (Gmsh uses / even on Windows)
static std::string fwdSlash(std::string p) {
    for (auto& c : p) if (c=='\\') c='/';
    return p;
}
// Backslashify path for Windows cmd.exe / batch files
static std::string backSlash(std::string p) {
    for (auto& c : p) if (c=='/') c='\\';
    return p;
}

static bool writeGeoScript(const std::string& geoPath,
                            const std::string& stlPath,
                            const std::string& mshPath,
                            const AnalysisResult& ar,
                            const Cfg& cfg, std::string& err) {
    std::ofstream f(geoPath);
    if (!f.is_open()) { err = "Cannot write geo: " + geoPath; return false; }

    f << "// KooRemapper meshfix\n";
    f << "Merge \"" << fwdSlash(stlPath) << "\";\n";
    // Classify STL surface triangles into topological surfaces/curves/points,
    // then create parametric geometry so a volume can be defined.
    // Angle threshold 40° works for most engineering geometry.
    f << "ClassifySurfaces{40 * Pi / 180, 1, 1, Pi / 2};\n";
    f << "CreateGeometry;\n";
    f << "s() = Surface{:};\n";
    f << "sl = newsl; Surface Loop(sl) = {s()};\n";
    f << "v  = newv;  Volume(v) = {sl};\n\n";

    if (cfg.adaptive && ar.thinFieldOk) {
        // Thin geometry: use only the 4 in-plane corners (not all 8 bbox corners).
        // The 8-corner field floods the thin dimension; 4 in-plane corners with a
        // smaller decay keep the fine zone confined to the corner XY regions.
        // Also uses lcMinField (= minBboxDim/minLayersThin ≥ lcMin) so the fine
        // zone matches the layer-count constraint, not the absolute lc_min.
        f << std::scientific;

        // Detect thin axis (the bbox dimension index with minimum size)
        double bd[3]={ar.bMax[0]-ar.bMin[0], ar.bMax[1]-ar.bMin[1], ar.bMax[2]-ar.bMin[2]};
        int ta  = (int)(std::min_element(bd,bd+3)-bd); // thin axis
        int a0  = (ta+1)%3, a1 = (ta+2)%3;             // in-plane axes
        double cThin = (ar.bMin[ta]+ar.bMax[ta])*0.5;  // center of thin dim

        // 4 in-plane corner coordinates: (bMin/bMax a0) × (bMin/bMax a1) × cThin
        double pts[4][3];
        for (int k=0;k<4;++k) {
            pts[k][ta] = cThin;
            pts[k][a0] = (k&1) ? ar.bMax[a0] : ar.bMin[a0];
            pts[k][a1] = (k&2) ? ar.bMax[a1] : ar.bMin[a1];
        }
        auto dsq = [&](int k)->std::string{
            std::string dx=mf_axisMinus("x",pts[k][0]), dy=mf_axisMinus("y",pts[k][1]), dz=mf_axisMinus("z",pts[k][2]);
            return dx+"*"+dx+"+"+dy+"*"+dy+"+"+dz+"*"+dz;
        };
        std::string distExpr="Sqrt(Min(Min("+dsq(0)+","+dsq(1)+"),Min("+dsq(2)+","+dsq(3)+")))";
        f<<"Field[1] = MathEval;\nField[1].F = \""<<distExpr<<"\";\n\n";

        // Smaller decay (4×) so the fine zone doesn't spread across the plate
        double distMin = ar.lcMinField * 2.0;
        double distMax = ar.lcMinField * 4.0;
        f<<"Field[2] = Threshold;\n"
         <<"Field[2].InField = 1;\n"
         <<"Field[2].SizeMin = "<<ar.lcMinField<<";\n"
         <<"Field[2].SizeMax = "<<ar.lcMaxEff<<";\n"
         <<"Field[2].DistMin = "<<distMin<<";\n"
         <<"Field[2].DistMax = "<<distMax<<";\n\n";
        f<<"Field[3] = MathEval;\nField[3].F = \""<<cfg.lcTarget<<"\";\n\n";
        f<<"Field[4] = Min;\nField[4].FieldsList = {2,3};\nBackground Field = 4;\n\n";
    }

    if (cfg.adaptive && !ar.geomThin) {
        // MathEval distance to the 8 bbox corners — no embedded Point entities.
        // Skipped for thin geometry (handled above with 4 in-plane corners).
        // Field[1] = sqrt(min distance² to any of the 8 corners).
        // Field[2] = Threshold on that distance: lc_min near corners → lc_max far away.
        // Field[3] = uniform lc_target background.
        // Field[4] = Min(2,3) as background field.
        f << std::scientific;

        // Build Min-tree of squared distances to 8 corners (balanced, depth 3).
        // Corner index i: bit2=x, bit1=y, bit0=z.
        auto dsq = [&](int idx) -> std::string {
            double cx = (idx&4) ? ar.bMax[0] : ar.bMin[0];
            double cy = (idx&2) ? ar.bMax[1] : ar.bMin[1];
            double cz = (idx&1) ? ar.bMax[2] : ar.bMin[2];
            std::string dx=mf_axisMinus("x",cx), dy=mf_axisMinus("y",cy), dz=mf_axisMinus("z",cz);
            return dx+"*"+dx+"+"+dy+"*"+dy+"+"+dz+"*"+dz;
        };
        auto minPair = [](const std::string& a, const std::string& b){
            return "Min(" + a + "," + b + ")";
        };
        std::string m01=minPair(dsq(0),dsq(1)), m23=minPair(dsq(2),dsq(3));
        std::string m45=minPair(dsq(4),dsq(5)), m67=minPair(dsq(6),dsq(7));
        std::string distExpr = "Sqrt(" + minPair(minPair(m01,m23), minPair(m45,m67)) + ")";

        f << "Field[1] = MathEval;\n"
          << "Field[1].F = \"" << distExpr << "\";\n\n";

        double distMin = ar.lcMinField * 2.0;
        double distMax = ar.lcMinField * cfg.decayFactor;
        f << "Field[2] = Threshold;\n"
          << "Field[2].InField = 1;\n"
          << "Field[2].SizeMin = " << ar.lcMinField << ";\n"
          << "Field[2].SizeMax = " << ar.lcMaxEff << ";\n"
          << "Field[2].DistMin = " << distMin << ";\n"
          << "Field[2].DistMax = " << distMax << ";\n\n";

        f << "Field[3] = MathEval;\n"
          << "Field[3].F = \"" << cfg.lcTarget << "\";\n\n";

        f << "Field[4] = Min;\nField[4].FieldsList = {2,3};\n"
          << "Background Field = 4;\n\n";
    }

    f << "Mesh.CharacteristicLengthMin = " << ar.lcMinEff << ";\n"
      << "Mesh.CharacteristicLengthMax = " << ar.lcMaxEff << ";\n"
      << "Mesh.CharacteristicLengthExtendFromBoundary = 1;\n"
      << "Mesh.Algorithm3D = " << algoCode(cfg.algorithm) << ";\n"
      << "Mesh.OptimizeThreshold = 0.5;\n"
      << "Mesh.Optimize = 1;\n"
      << "Mesh.OptimizeNetgen = " << (cfg.optimizeNetgen?1:0) << ";\n"
      << "Mesh.MshFileVersion = 2.2;\n\n";
    // Mesh 2 first: Gmsh creates a new surface mesh obeying the MathEval size
    // field → corner triangles at lc_min, flat faces at lc_target.
    // Mesh 3 then uses this surface → much better corner TET4.
    // Skip for thin geometry: Mesh 2 would create very fine surface elements
    // (lc_min << lc_target) that fill the thin dimension and hurt quality.
    if (!ar.geomThin)
        f << "Mesh 2;\n";
    f << "Mesh 3;\n";
    // Extra Netgen passes — skipped for thin geometry.
    if (!ar.geomThin)
        for (int i = 0; i < cfg.optimizePasses; ++i)
            f << "OptimizeMesh \"Netgen\";\n";
    f << "Save \"" << fwdSlash(mshPath) << "\";\n";
    if (std::string why; !KooRemapper::deck_write::finish(f, geoPath, &why)) { err = "geo 쓰기가 멈췄다: " + why; return false; }   // L-18
    return true;
}

// ─────────────────────────────────────────────────────────────────────────────
// Gmsh subprocess
// ─────────────────────────────────────────────────────────────────────────────

#ifndef _WIN32
// 셸에 넘길 경로를 작은따옴표로 감싼다 — 예전엔 "..." 로만 감싸 이름 안의 " 가 인자를 어긋나게 해
// gmsh 가 -parse_and_exit 없이 떠서 응답 없이 멈췄고, $·` 는 셸이 먼저 풀어버렸다
static std::string shQuote(const std::string& p) {
    std::string q = "'";
    for (char c : p) {
        if (c == '\'') q += "'\\''";
        else q += c;
    }
    return q + "'";
}

// 후보가 정말 gmsh 인가 — `--version` 을 **실제로 돌려** 확인한다.
//
// ⚠ 파일이 있다고 gmsh 인 것은 아니다(2026-09-25, P1-9). 개발 박스의 `~/.local/bin/gmsh` 는
// 깨진 파이썬 래퍼인데 예전 탐색은 그것을 집었고, meshfix 는 한참 뒤에 `Gmsh failed
// (exit 32512)` 라는 뜻 모를 코드로 죽었다. 실사용 컨테이너에서도 홈 바인드로 같은 일이 났다.
// 여기서 한 번 돌려 보면 그 자리가 사라진다 — `--version` 은 즉시 끝나고 stdout 에 `4.14.1`
// 같은 줄을 낸다.
static bool gmshResponds(const std::string& path, std::string* version) {
    std::string cmd = shQuote(path) + " --version 2>" +
#ifdef _WIN32
                      std::string("NUL");
#else
                      std::string("/dev/null");
#endif
#ifdef _WIN32
    FILE* fp = _popen(cmd.c_str(), "r");
#else
    FILE* fp = popen(cmd.c_str(), "r");
#endif
    if (!fp) return false;
    char buf[256] = {};
    std::string first;
    if (std::fgets(buf, sizeof(buf), fp)) first = buf;
#ifdef _WIN32
    int rc = _pclose(fp);
#else
    int rc = pclose(fp);
#endif
    while (!first.empty() && (first.back() == '\n' || first.back() == '\r' || first.back() == ' '))
        first.pop_back();
    // 판정은 느슨하게 — rc 가 0 이고 출력 어딘가에 `4.14.1` 같은 판번호가 있으면 받아들인다.
    // 첫 글자가 숫자여야 한다고 못 박으면 **정상 래퍼**가 걸린다(`cp (GNU coreutils) 8.32`).
    // 깨진 파이썬 래퍼는 rc≠0 이므로 이 느슨한 판정으로도 걸러진다.
    if (rc != 0 || first.empty()) return false;
    bool hasVer = false;
    for (size_t k = 0; k + 1 < first.size(); ++k) {
        if (std::isdigit(static_cast<unsigned char>(first[k])) && first[k + 1] == '.' &&
            k + 2 < first.size() && std::isdigit(static_cast<unsigned char>(first[k + 2]))) {
            hasVer = true;
            break;
        }
    }
    if (!hasVer) return false;
    if (version) *version = first;
    return true;
}

// 탐색이 거절한 후보들(사람이 읽을 이유와 함께). 못 찾았을 때 메시지에 싣는다.

#else
// 배치 파일 한 줄에 넣을 경로를 큰따옴표로 감싼다 — 공백·& ( ) ^ 는 따옴표 안에서 글자로 남지만
// %는 따옴표 안에서도 변수로 풀리므로 배치 규칙대로 %% 로 escape 한다.
// 예전엔 그냥 "..." 로 감싸서 'C:\%TEMP%\out' 같은 폴더가 엉뚱한 경로로 바뀌었다.
static std::string batQuote(const std::string& p) {
    std::string q = "\"";
    for (char c : p) {
        if (c == '%') q += "%%";
        else q += c;
    }
    return q + "\"";
}
// 큰따옴표·줄바꿈이 든 경로는 어떤 인용으로도 배치 한 줄을 지킬 수 없다(윈도 파일명에 " 는 애초에 못 쓴다).
// 예전엔 그대로 "..." 안에 넣어 인용이 어긋난 채 명령이 쪼개졌다 — 지금은 실행 전에 거부한다.
static bool batUnsafe(const std::string& p) {
    return p.find('"')  != std::string::npos ||
           p.find('\n') != std::string::npos ||
           p.find('\r') != std::string::npos;
}
#endif

// gmsh 가 상한에 걸려 멈췄는가(B9) — 부르는 쪽이 「gmsh 실패」 와 갈라 말하고 polish 도 멈춘다
enum class GmshStop { None, Timeout, LogCap };

#ifndef _WIN32
static void writeAllFd(int fd, const char* p, size_t n) {
    while (n > 0) {
        const ssize_t w = ::write(fd, p, n);
        if (w < 0) {
            if (errno == EINTR) continue;
            return;   // 로그는 살펴보기용이다 — 못 써도 gmsh 출력은 계속 비운다(관이 차서 gmsh 가 멈추지 않게)
        }
        p += w;
        n -= (size_t)w;
    }
}
#endif

#ifndef _WIN32
// gmsh 지킴이(자식 A)의 SIGTERM 처리 — 부모(KooRemapper)가 죽으면(PR_SET_PDEATHSIG) 제 프로세스 그룹 전부를 SIGKILL(자기 포함)
static void meshfixKillOwnGroup(int) { ::kill(0, SIGKILL); }
#endif

static bool runGmsh(const std::string& gmshExe,
                    const std::string& geoPath,
                    const std::string& mshPath,   // check for output as success criterion
                    const std::string& logPath, std::string& err,
                    double timeoutS, double logMaxMb, GmshStop& stop) {
    stop = GmshStop::None;
#ifdef _WIN32
    (void)timeoutS; (void)logMaxMb;   // Windows 판은 상한을 걸지 않는다(예전 그대로 — 못 쟀다)
    // All paths normalized to backslash for cmd.exe; geo path stays forward-slash for Gmsh
    std::string gmshNative = backSlash(gmshExe);
    std::string geoNative  = backSlash(geoPath);
    std::string logNative  = backSlash(logPath);
    // Use a .bat file: avoids system() double-quote nesting on Windows
    std::string batPath = backSlash(logPath) + ".bat";
    if (batUnsafe(gmshNative) || batUnsafe(geoNative) ||
        batUnsafe(logNative)  || batUnsafe(batPath)) {
        err = "Path contains a quote or newline — cannot run Gmsh safely: " + geoPath;
        return false;
    }
    {
        std::ofstream bat(batPath);
        bat << "@echo off\r\n";
        bat << batQuote(gmshNative) << " " << batQuote(geoNative) << " -v 3 -parse_and_exit"
            << " > " << batQuote(logNative) << " 2>&1\r\n";
    }
    // cmd /c ""batpath"" — 바깥 한 겹은 cmd 가 벗겨 내고 안쪽 한 겹이 경로를 감싼 채 남는다.
    // 예전처럼 한 겹만 쓰면 경로에 & ( ) ^ 가 있을 때 cmd 가 따옴표를 통째로 벗겨 명령이 쪼개졌다.
    // (명령줄의 % 는 배치 안과 달리 escape 할 방법이 없어 %VAR% 폴더명은 여전히 풀린다 — 예전과 같다)
    std::string cmd = "cmd /c \"\"" + batPath + "\"\"";
    int ret = std::system(cmd.c_str());
    { std::error_code ec; fs::remove(batPath, ec); }
#else
    // ★상한(2026-12-03 · B9) — 예전엔 `std::system` 한 줄(`> log 2>&1`)이라 시간 · 로그 크기에 끝이 없었다. 이제 gmsh 를 자식으로 띄워
    //   그 출력을 관으로 받아 로그에 쓰고, 벽시계 `gmsh_timeout_s` 나 로그 `gmsh_log_max_mb` 를 넘으면 자식의 **프로세스 그룹**을
    //   SIGKILL 로 죽인다(래퍼 스크립트가 띄운 gmsh 까지). 자식은 제 그룹을 만드므로 바깥에서 이 바이너리의 그룹을 죽이면(플랫폼
    //   실행기 `_kill_proc_group`) 못 닿는다 — 그래서 자식은 그 그룹에 남아 지키는 프로세스(지킴이)이고 gmsh 셸은 그 아래 손주다.
    //   이 프로세스가 죽으면 지킴이가 그룹째 죽인다(2026-12-04 · 리뷰 14 — 래퍼가 exec 없이 띄운 gmsh 까지).
    //   로그 상한은 이 프로세스의 파일 크기 상한(`prlimit --fsize`)이 더 작으면 그것까지다 — 넘겨 쓰면 SIGXFSZ 가 이 프로세스를 죽인다
    const double capBytes = logMaxMb * 1024.0 * 1024.0;
    const long long capWanted = capBytes >= 9.0e18 ? std::numeric_limits<long long>::max() : (long long)capBytes;
    long long logCap = capWanted;
    {
        struct rlimit rl{};
        if (::getrlimit(RLIMIT_FSIZE, &rl) == 0 && rl.rlim_cur != RLIM_INFINITY && (long long)rl.rlim_cur < logCap)
            logCap = (long long)rl.rlim_cur;
    }
    const std::string cmd = "exec " + shQuote(gmshExe) + " " + shQuote(geoPath) + " -v 3 -parse_and_exit";
    const int logFd = ::open(logPath.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (logFd < 0) {
        err = "Gmsh 로그를 열지 못했다: " + logPath + " — " + std::strerror(errno);
        return false;
    }
    int pfd[2];
#ifdef __linux__
    const bool piped = ::pipe2(pfd, O_CLOEXEC) == 0;
#else   // macOS 에는 pipe2 가 없다
    const bool piped = ::pipe(pfd) == 0 && ::fcntl(pfd[0], F_SETFD, FD_CLOEXEC) == 0 && ::fcntl(pfd[1], F_SETFD, FD_CLOEXEC) == 0;
#endif
    if (!piped) {
        err = std::string("gmsh 출력 관을 열지 못했다 — ") + std::strerror(errno);
        ::close(logFd);
        return false;
    }
    // ★SIGCHLD 기본 처분(2026-12-04 · 리뷰 13) — 띄운 쪽(파이썬 실행기 · 데몬)이 SIGCHLD 를 무시(SIG_IGN)한 채 넘기면 끝난 자식이
    //   저절로 거둬져 waitpid 가 ECHILD 로 끝을 못 보고 gmsh_timeout_s 까지 돌았다(gmsh 는 1 초에 끝났는데 15 초 뒤 시간 상한 오류).
    //   이 호출 동안만 기본으로 돌리고 끝에 되돌린다 — 그래도 ECHILD 면 끝난 것으로 본다(아래 고리)
    struct ChldDefault {
        struct sigaction old {};
        bool set = false;
        ChldDefault() {
            struct sigaction d {};
            d.sa_handler = SIG_DFL;
            sigemptyset(&d.sa_mask);
            set = ::sigaction(SIGCHLD, &d, &old) == 0;
        }
        ~ChldDefault() { if (set) ::sigaction(SIGCHLD, &old, nullptr); }
    } chldDefault;
    const pid_t parent = ::getpid();
    const pid_t pid = ::fork();
    if (pid < 0) {
        err = std::string("gmsh 를 띄우지 못했다(fork) — ") + std::strerror(errno);
        ::close(pfd[0]); ::close(pfd[1]); ::close(logFd);
        return false;
    }
    if (pid == 0) {   // 자식 A — gmsh 그룹의 지킴이(exec 하지 않는다). 비동기 신호에 안전한 호출만
        // ★2026-12-04 · 리뷰 14 — 예전엔 자식이 곧 셸이 되어 PR_SET_PDEATHSIG(SIGKILL)로 이 프로세스와 같이 죽었지만, 래퍼가 exec 없이
        //   띄운 gmsh(손주)는 그 신호를 받지 못해 바깥에서 KooRemapper 를 죽이면 남았다. 이제 A 가 그룹을 만들고 셸(손주 B)을 띄운 뒤
        //   남아 지킨다 — 부모가 죽으면 A 가 SIGTERM 을 받아(PDEATHSIG) 제 그룹 전부(B · 래퍼가 띄운 gmsh · 그 뒤 프로세스)를 SIGKILL 한다.
        //   B 가 끝나면 그 종료를 그대로 넘기고 끝난다(신호로 죽었으면 128 + 신호 번호)
        ::setpgid(0, 0);
#ifdef __linux__
        {
            struct sigaction sa {};
            sa.sa_handler = meshfixKillOwnGroup;
            sigemptyset(&sa.sa_mask);
            ::sigaction(SIGTERM, &sa, nullptr);
        }
        ::prctl(PR_SET_PDEATHSIG, SIGTERM);
        if (::getppid() != parent) ::_exit(127);   // 그 사이에 부모가 이미 죽었다
#else
        (void)parent;
#endif
        const pid_t a = ::getpid();
        const pid_t b = ::fork();
        if (b < 0) ::_exit(127);
        if (b == 0) {   // 손주 B — gmsh(셸이 exec 로 gmsh · 래퍼가 된다)
#ifdef __linux__
            struct sigaction d {};
            d.sa_handler = SIG_DFL;
            sigemptyset(&d.sa_mask);
            ::sigaction(SIGTERM, &d, nullptr);
            ::prctl(PR_SET_PDEATHSIG, SIGKILL);   // 지킴이가 죽으면 같이
            if (::getppid() != a) ::_exit(127);
#else
            (void)a;
#endif
            ::dup2(pfd[1], STDOUT_FILENO);
            ::dup2(pfd[1], STDERR_FILENO);
            ::execl("/bin/sh", "sh", "-c", cmd.c_str(), (char*)nullptr);
            ::_exit(127);
        }
        ::close(pfd[0]);   // 지킴이는 관 · 로그를 쥐지 않는다 — gmsh 가 닫으면 부모가 끝을 본다
        ::close(pfd[1]);
        ::close(logFd);
        int st = 0;
        while (::waitpid(b, &st, 0) < 0)
            if (errno != EINTR) ::_exit(127);
        if (WIFEXITED(st)) ::_exit(WEXITSTATUS(st));
        if (WIFSIGNALED(st)) ::_exit(128 + WTERMSIG(st));
        ::_exit(127);
    }
    ::setpgid(pid, pid);   // 부모 쪽에서도 — 자식이 setpgid 앞일 때 그룹을 죽이는 틈을 없앤다(이미 exec 했으면 EACCES · 상관없다)
    ::close(pfd[1]);

    using Clock = std::chrono::steady_clock;
    const auto t0 = Clock::now();
    long long received = 0;
    bool eof = false, exited = false;
    int ret = 0;
    Clock::time_point exitedAt{};
    std::vector<char> buf(1 << 16);
    while (!(eof && exited)) {
        if (!exited) {
            // 지킴이(A)가 끝났는가 — 거두기 전에(WNOWAIT) 그룹에 남은 것(래퍼가 뒤에 띄워 둔 프로세스)을 죽인다. A 가 좀비인 동안은
            //   그룹 번호가 다시 쓰이지 않는다. 그다음 거둔다
            siginfo_t si {};
            si.si_pid = 0;
            const int w = ::waitid(P_PID, (id_t)pid, &si, WEXITED | WNOHANG | WNOWAIT);
            if (w == 0 && si.si_pid == pid) {
                ::kill(-pid, SIGKILL);
                while (::waitpid(pid, &ret, 0) < 0 && errno == EINTR) {}
                exited = true;
                exitedAt = Clock::now();
            } else if (w < 0 && errno == ECHILD) {   // 이미 거둬졌다(SIGCHLD 를 기본으로 돌리지 못했을 때)
                exited = true;
                exitedAt = Clock::now();
            }
        }
        // 자식은 끝났는데 출력이 안 닫힌다(래퍼가 뒤에 띄운 프로세스가 쥐고 있다) — 2 초 비운 뒤 놓는다(예전 `system` 도 그것은 안 기다렸다)
        if (exited && Clock::now() - exitedAt > std::chrono::seconds(2)) break;
        const double left = timeoutS - std::chrono::duration<double>(Clock::now() - t0).count();
        if (left <= 0.0) { stop = GmshStop::Timeout; break; }
        const int waitMs = (int)std::max(1.0, std::min(200.0, left * 1000.0));
        if (eof) { ::poll(nullptr, 0, std::min(waitMs, 20)); continue; }   // 출력은 닫혔고 아직 돈다 — 끝나기를 본다
        struct pollfd pf{pfd[0], POLLIN, 0};
        const int pr = ::poll(&pf, 1, waitMs);
        if (pr < 0 && errno != EINTR) eof = true;
        if (pr <= 0) continue;
        const ssize_t n = ::read(pfd[0], buf.data(), buf.size());
        if (n < 0) { if (errno != EINTR && errno != EAGAIN) eof = true; continue; }
        if (n == 0) { eof = true; continue; }
        const long long room = logCap - received;
        writeAllFd(logFd, buf.data(), (size_t)std::max(0LL, std::min<long long>(n, room)));
        received += n;
        if (received > logCap) { stop = GmshStop::LogCap; break; }
    }
    if (stop != GmshStop::None) {
        ::kill(-pid, SIGKILL);   // 그룹째 — 래퍼가 띄운 gmsh · 고아가 된 그룹원까지
        if (!exited) while (::waitpid(pid, &ret, 0) < 0 && errno == EINTR) {}
    }
    ::close(pfd[0]);
    ::close(logFd);
    if (stop != GmshStop::None) {
        std::error_code ec;
        fs::remove(mshPath, ec);   // 반쯤 쓴 .msh 는 남기지 않는다 — 덱은 아예 쓰지 않는다
        char what[256];
        if (stop == GmshStop::Timeout)
            std::snprintf(what, sizeof(what), "gmsh 가 시간 상한 gmsh_timeout_s = %g 초를 넘어 gmsh 프로세스 그룹을 죽였다", timeoutS);
        else if (logCap < capWanted)
            std::snprintf(what, sizeof(what), "gmsh 로그가 상한 %lld 바이트(이 프로세스의 파일 크기 상한 — gmsh_log_max_mb = %g MB 보다 "
                          "작다)를 넘어 gmsh 프로세스 그룹을 죽였다", logCap, logMaxMb);
        else
            std::snprintf(what, sizeof(what), "gmsh 로그가 상한 gmsh_log_max_mb = %g MB 를 넘어 gmsh 프로세스 그룹을 죽였다", logMaxMb);
        err = std::string(what) + " — 덱을 쓰지 않았다" + (stop == GmshStop::LogCap ? "(로그는 상한에서 잘렸다)" : "") +
              ". See log: " + logPath;
        return false;
    }
    // ★gmsh 가 신호로 죽었거나(지킴이가 128 + 신호로 넘긴다) 128 이상으로 끝났으면(셸 래퍼의 「exit 139」 꼴) .msh 를 믿지 않는다
    //   (2026-12-04 · 리뷰 — 반쯤 쓴 .msh 로 사면체가 빠진 덱을 rc 0 으로 냈다). 1 같은 작은 코드는 경고로 끝나도 .msh 가 멀쩡할 수
    //   있어 예전처럼 .msh 를 본다 — 그 .msh 가 끝까지 쓰였는지는 parseMsh2 가 센다
#endif
#ifndef _WIN32
    const int code = WIFEXITED(ret) ? WEXITSTATUS(ret) : (WIFSIGNALED(ret) ? 128 + WTERMSIG(ret) : 0);
    if (code >= 128) {
        std::error_code ec;
        fs::remove(mshPath, ec);   // 반쯤 쓴 .msh 는 남기지 않는다
        err = "gmsh 가 비정상으로 끝났다(종료 코드 " + std::to_string(code) + " — 128 + 신호 " + std::to_string(code - 128) +
              ") — .msh 를 믿지 않는다 · 덱을 쓰지 않았다. See log: " + logPath;
        return false;
    }
#else
    const int code = ret;
#endif
    // Gmsh may return exit code 1 for warnings (e.g. ClassifySurfaces recursion)
    // even when the mesh was successfully written. Trust the output file.
    if (fs::exists(mshPath)) return true;
    err = "Gmsh failed (exit " + std::to_string(code) + "). See log: " + logPath;
    return false;
}

// ─────────────────────────────────────────────────────────────────────────────
// MSH2 parser
// ─────────────────────────────────────────────────────────────────────────────

struct MshNode { int id; double x,y,z; };
struct MshElem { int id; std::array<int,4> nodes; }; // TET4 only

static bool parseMsh2(const std::string& path,
                       std::vector<MshNode>& nodes,
                       std::vector<MshElem>& elems,
                       std::string& err) {
    std::ifstream f(path);
    if (!f.is_open()) { err = "Cannot open Gmsh output: " + path; return false; }

    std::string line;
    enum { NONE, NODE_S, ELEM_S } sec = NONE;
    bool countRead = false;
    // ★끝까지 쓰였는가(2026-12-04 · 리뷰 — gmsh 가 쓰다 죽은 .msh 로 사면체가 빠진 덱을 rc 0 으로 냈다) — $EndNodes · $EndElements 가
    //   있고 머리의 개수만큼 줄을 읽었는지 센다. 모자라면 rc 1
    long long nodeDecl = -1, elemDecl = -1, nodeLines = 0, elemLines = 0;
    bool endNodes = false, endElems = false;

    while (std::getline(f, line)) {
        while (!line.empty() && (line.back()=='\r'||line.back()=='\n')) line.pop_back();
        if (line=="$MeshFormat"||line=="$EndMeshFormat") continue;
        if (line=="$Nodes")        { sec=NODE_S; countRead=false; continue; }
        if (line=="$EndNodes")     { sec=NONE; endNodes=true; continue; }
        if (line=="$Elements")     { sec=ELEM_S; countRead=false; continue; }
        if (line=="$EndElements")  { sec=NONE; endElems=true; continue; }
        if (!line.empty()&&line[0]=='$') { sec=NONE; continue; }

        std::istringstream iss(line);
        if (sec==NODE_S) {
            if (!countRead) { countRead=true; if (!(iss >> nodeDecl)) nodeDecl = -1; continue; } // count line
            MshNode n;
            if (iss >> n.id >> n.x >> n.y >> n.z) { nodes.push_back(n); ++nodeLines; }
        } else if (sec==ELEM_S) {
            if (!countRead) { countRead=true; if (!(iss >> elemDecl)) elemDecl = -1; continue; }
            int id,type,ntags;
            if (!(iss>>id>>type>>ntags)) continue;
            ++elemLines;
            for (int i=0;i<ntags;++i) { int tmp; iss>>tmp; }
            if (type==4) { // TET4
                MshElem e; e.id=id;
                if (iss>>e.nodes[0]>>e.nodes[1]>>e.nodes[2]>>e.nodes[3])
                    elems.push_back(e);
            }
            // type 2 = TRI3 surface elements → ignore
        }
    }
    if (nodes.empty()) { err="No nodes in Gmsh output (MSH2 expected)"; return false; }
    if (!endNodes || !endElems || nodeDecl != nodeLines || elemDecl != elemLines) {
        err = "Gmsh 산출 .msh 가 끝까지 쓰이지 않았다(절점 " + std::to_string(nodeLines) + " / " + std::to_string(nodeDecl) + " · 요소 " +
              std::to_string(elemLines) + " / " + std::to_string(elemDecl) + (endElems ? "" : " · $EndElements 없음") +
              ") — gmsh 가 쓰다 멈췄다. 덱을 쓰지 않았다: " + path;
        return false;
    }
    if (elems.empty()) { err="No TET4 elements in Gmsh output";          return false; }
    return true;
}

// ─────────────────────────────────────────────────────────────────────────────
// Build final node/element lists with resolved model IDs
// ─────────────────────────────────────────────────────────────────────────────

struct FinalNode { int id; double x,y,z; };
struct FinalElem { int id; std::array<int,4> nodes; };

// For fixed mode: match Gmsh surface nodes to original model nodes by coordinate
// 그 파트의 경계(표면) 절점 — 파트 안에서 요소 하나만 쓰는 면의 절점. `fixed` 의 짝 찾기와 `preview` 가 같이 쓴다.
static std::set<int> partBoundaryNodes(const Mesh& mesh, int pid) {
    using FaceKey = std::array<int,3>;
    std::map<FaceKey,int> fc;
    for (auto& [eid,e] : mesh.elements) {
        if (e.partId!=pid||!isTet4(e)) continue;
        int t[4]; getTet(e,t);
        for (int fi=0;fi<4;++fi) {
            FaceKey key={t[TF[fi][0]],t[TF[fi][1]],t[TF[fi][2]]};
            std::sort(key.begin(),key.end());
            fc[key]++;
        }
    }
    std::set<int> bndIds;
    for (auto& [key,cnt] : fc)
        if (cnt==1) for (int n : key) bndIds.insert(n);
    return bndIds;
}

// 다시 짜면 지워질 절점 — 그 파트 TET4 의 절점 가운데 다른 파트가 쓰지 않는 것. `fixed` 면 이 가운데 gmsh 가 짝을
// 찾은 표면 절점은 남는다(그것은 gmsh 를 돌려야 안다). 실제 실행(11.)과 `preview` 가 같은 판정을 쓴다.
static std::set<int> removalCandidates(const Mesh& mesh, int pid) {
    std::set<int> out;
    for (auto& [eid,e] : mesh.elements) {
        if (e.partId!=pid||!isTet4(e)) continue;
        int t[4]; getTet(e,t);
        for (int i=0;i<4;++i) out.insert(t[i]);
    }
    for (auto& [eid,e] : mesh.elements) {
        if (e.partId==pid) continue;
        for (int i=0;i<Element::NUM_NODES;++i) out.erase(e.nodeIds[i]);
    }
    return out;
}

// 절점 `nodes` 를 가리키는 칸 — 주 덱과 인클루드 닫힘. 칸 자리는 정본(`parser/NodeRefs` — `info --strict` 와 같은 함수).
// 원문을 통째로 들지 않고 절점을 가리킬 수 있는 블록만 담는다(700MB 덱). 줄 번호는 원래 번호(1-기반)다.
struct NodeRefHit {
    std::string file;   // 비었으면 주 덱
    size_t line = 0;    // 1-기반
    std::string kw;
    int node = 0;
    int col = -1, width = 0;   // col < 0 — 자유형식·어긋난 줄이라 제자리에 바꿔 쓸 수 없다
};
static std::vector<NodeRefHit> refsToNodes(const std::string& model, const std::set<int>& nodes) {
    std::vector<NodeRefHit> hits;
    int deckFw = 8;
    bool seenKeyword = false;
    auto scanStream = [&](std::istream& in, const std::string& shown, bool isMain) {
        std::vector<std::string> L;
        std::vector<size_t> orig;
        bool on = false;
        size_t no = 0;
        for (std::string ln; std::getline(in, ln);) {
            ++no;
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다)
                const std::string kw = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(ln));
                if (isMain && KooRemapper::isKeywordCardName(kw) && !seenKeyword) {   // 덱 폭은 첫 `*KEYWORD` 가 정한다
                    deckFw = KooRemapper::deckFieldWidth({ln});
                    seenKeyword = true;
                }
                on = KooRemapper::noderefs::mayReference(kw);
            }
            if (on) { L.push_back(ln); orig.push_back(no); }
        }
        L = KooRemapper::mergemat::solvedAgainstDeck(L, model, deckFw);
        const auto sc = KooRemapper::noderefs::find(L, deckFw, [&nodes](int v) { return nodes.count(v) > 0; });
        for (const auto& r : sc.refs)
            hits.push_back({shown, orig[r.line], KooRemapper::noderefs::keywordOf(L, r), r.value, r.col, r.width});
    };
    {
        std::ifstream mf(model);
        scanStream(mf, "", true);
    }
    if (KooRemapper::include_scan::scanFile(model).count > 0) {
        std::vector<std::string> mainLines;
        std::ifstream mf(model);
        for (std::string ln; std::getline(mf, ln);) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            mainLines.push_back(ln);
        }
        const auto incl = KooRemapper::include_closure::readScan(model, mainLines);
        for (const auto& f : incl.files) {
            std::string text;
            for (const auto& ln : f.lines) { text += ln; text += '\n'; }
            std::istringstream is(text);
            scanStream(is, f.path, false);
        }
    }
    return hits;
}

// `preview: true` — gmsh 를 돌리지 않고, 다시 짜면 지워질 절점을 가리키는 카드를 미리 짚는다. 실제 실행이
// 멈출 칸(인클루드 안 · 자유형식 줄 · 내부 절점)이 하나라도 있으면 rc 1. 표면 절점은 gmsh 가 그 자리에 절점을
// 두는지에 달려 있어 단정하지 않는다(`fixed` 면 짝을 찾은 표면 절점은 원래 번호가 남는다).
static int previewReferences(const Cfg& cfg, const Mesh& mesh, ConsoleOutput& console) {
    const auto cand = removalCandidates(mesh, cfg.pid);
    const auto bnd = partBoundaryNodes(mesh, cfg.pid);
    const auto hits = refsToNodes(cfg.model, cand);
    console.header("Preview — 다시 짜면 지워질 절점을 가리키는 카드");
    console.keyValue("지울 후보 절점", std::to_string(cand.size()) + "  (그중 표면 " +
                     std::to_string(std::count_if(cand.begin(), cand.end(), [&](int n) { return bnd.count(n) > 0; })) + ")");
    if (hits.empty()) {
        console.success("가리키는 카드가 없다 — 이 재메시는 절점 참조를 깨지 않는다");
        return 0;
    }
    size_t stop = 0, maybe = 0;
    const bool fixed = (cfg.boundaryNodes == "fixed");
    size_t shown = 0;
    for (size_t k = 0; k < hits.size(); ++k) {
        const auto& h = hits[k];
        std::string why;
        bool certain = true;
        if (!h.file.empty()) why = "인클루드 안이라 바꿔 쓸 수 없다 — 멈춘다";
        else if (h.col < 0) why = "자유형식 줄이라 바꿔 쓸 수 없다 — 멈춘다";
        else if (!bnd.count(h.node)) why = "내부 절점 — 다시 짠 메시에 같은 자리 절점이 거의 없다 — 멈춘다";
        else {
            certain = false;
            why = fixed ? "표면 절점 — gmsh 가 짝을 찾으면 원래 번호가 남는다"
                        : "표면 절점 — gmsh 가 같은 자리(snap_tolerance)에 절점을 두면 새 번호로 바꿔 쓴다";
        }
        (certain ? stop : maybe)++;
        if (shown++ < 20)
            console.println("  line " + std::to_string(h.line) + " " + h.kw + ": 절점 " + std::to_string(h.node) +
                            " — " + why + (h.file.empty() ? "" : " — 인클루드 " + h.file));
    }
    if (shown > 20) console.println("  … 외 " + std::to_string(shown - 20) + "곳");
    console.println("  모두 " + std::to_string(hits.size()) + "곳 — 멈출 칸 " + std::to_string(stop) +
                    " · gmsh 에 달린 칸 " + std::to_string(maybe));
    if (stop > 0) {
        console.error("이대로 돌리면 멈춘다 — 그 카드를 남는 절점이나 세트로 옮기거나, 표면 절점이면 boundary_nodes: fixed");
        return 1;
    }
    console.success("멈출 칸은 없다 — 표면 절점 칸은 gmsh 결과에 따라 바꿔 쓰거나(같은 자리) 멈춘다");
    return 0;
}

static std::map<int,int> matchBoundaryNodes(const Mesh& mesh, int pid,
                                             const std::vector<MshNode>& gmshNodes,
                                             double tol) {
    const std::set<int> bndIds = partBoundaryNodes(mesh, pid);

    double tol2=tol*tol;
    std::map<int,int> result; // gmsh_id → orig_model_id
    for (auto& gn : gmshNodes) {
        for (int oid : bndIds) {
            const Node* on=mesh.getNode(oid); if(!on) continue;
            double dx=gn.x-on->position.x, dy=gn.y-on->position.y, dz=gn.z-on->position.z;
            if (dx*dx+dy*dy+dz*dz<=tol2) { result[gn.id]=oid; break; }
        }
    }
    return result;
}

static void buildFinalMesh(const Mesh& mesh, int pid,
                            const Cfg& cfg,
                            const std::vector<MshNode>& gmshNodes,
                            const std::vector<MshElem>& gmshElems,
                            std::vector<FinalNode>& finalNodes,
                            std::vector<FinalElem>& finalElems,
                            int& nodesAdded, int& elemsAdded,
                            ConsoleOutput& console, std::string& idWhy) {
    // 인클루드에 이미 있는 번호 위로 낸다(쪼갠 덱 = 쪼개지 않은 덱). 번호는 long long 으로 세고 정수 상한을 넘으면 `idWhy` 에
    // 적는다 — 예전엔 `최대값 + 1 + 차례` 가 넘쳐 -2147483648 부터의 절점 · 요소를 rc 0 으로 썼다(2026-11-22)
    const long long maxNid = std::max(mesh.getMaxNodeId(), cfg.idFloorNode);
    const long long maxEid = std::max(mesh.getMaxElementId(), cfg.idFloorElem);
    auto idOf = [&](long long v, const char* what) -> int {
        if (v > std::numeric_limits<int>::max()) {
            if (idWhy.empty()) idWhy = KooRemapper::ids::limitWhy(what, v);
            return std::numeric_limits<int>::max();
        }
        return (int)v;
    };

    std::map<int,int> gmshToFinal; // gmsh_id → final model node ID

    if (cfg.boundaryNodes == "fixed") {
        // Match Gmsh surface nodes to original model boundary nodes
        auto bndMap = matchBoundaryNodes(mesh, pid, gmshNodes, cfg.snapTolerance);
        console.keyValue("Boundary nodes matched", std::to_string(bndMap.size()));

        // Assign final IDs: boundary → orig, interior → new sequential
        int counter = 0;
        for (auto& gn : gmshNodes) {
            auto it = bndMap.find(gn.id);
            if (it != bndMap.end()) {
                gmshToFinal[gn.id] = it->second; // keep original ID
            } else {
                int newId = idOf(maxNid + 1 + counter++, "새 절점 번호");
                gmshToFinal[gn.id] = newId;
                finalNodes.push_back({newId, gn.x, gn.y, gn.z});
            }
        }
    } else {
        // free / snap: all gmsh nodes → new IDs
        int counter = 0;
        for (auto& gn : gmshNodes) {
            int newId = idOf(maxNid + 1 + counter++, "새 절점 번호");
            gmshToFinal[gn.id] = newId;
            finalNodes.push_back({newId, gn.x, gn.y, gn.z});
        }

        if (cfg.boundaryNodes == "snap") {
            // Snap new boundary nodes to nearest neighbor-part nodes within tolerance
            // Build set of all non-PID nodes
            std::vector<const Node*> neighborNodes;
            for (auto& [nid,nd] : mesh.nodes) {
                // Only keep nodes used by other parts
                bool usedByOther = false;
                for (auto& [eid,e] : mesh.elements) {
                    if (e.partId==pid) continue;
                    for (int i=0;i<Element::NUM_NODES;++i)
                        if (e.nodeIds[i]==nid) { usedByOther=true; break; }
                    if (usedByOther) break;
                }
                if (usedByOther) neighborNodes.push_back(&nd);
            }
            double tol2 = cfg.snapTolerance * cfg.snapTolerance;
            int snapped = 0;
            for (auto& fn : finalNodes) {
                for (auto* nn : neighborNodes) {
                    double dx=fn.x-nn->position.x, dy=fn.y-nn->position.y, dz=fn.z-nn->position.z;
                    if (dx*dx+dy*dy+dz*dz <= tol2) {
                        // remap: fn.id → nn->id
                        for (auto& [gid,fid] : gmshToFinal)
                            if (fid==fn.id) gmshToFinal[gid]=nn->id;
                        fn.id = -1; // mark for removal (duplicated with neighbor)
                        ++snapped;
                        break;
                    }
                }
            }
            // Remove snapped-away nodes
            finalNodes.erase(
                std::remove_if(finalNodes.begin(), finalNodes.end(),
                               [](const FinalNode& fn){ return fn.id<0; }),
                finalNodes.end());
            if (snapped > 0)
                console.keyValue("Snap: nodes merged to neighbor", std::to_string(snapped));
        }
    }

    // Build final elements
    int eCounter = 0;
    for (auto& ge : gmshElems) {
        FinalElem fe;
        fe.id = idOf(maxEid + 1 + eCounter++, "새 요소 번호");
        bool ok = true;
        for (int i=0;i<4;++i) {
            auto it = gmshToFinal.find(ge.nodes[i]);
            if (it==gmshToFinal.end()) { ok=false; break; }
            fe.nodes[i] = it->second;
        }
        if (ok) finalElems.push_back(fe);
    }

    nodesAdded = (int)finalNodes.size();
    elemsAdded = (int)finalElems.size();
}

// ─────────────────────────────────────────────────────────────────────────────
// Per-element scaled Jacobian (shared by reportQuality and polishMesh)
// ─────────────────────────────────────────────────────────────────────────────

static double mshJac(const std::map<int,std::array<double,3>>& nmap, const MshElem& e) {
    const int eIdx[6][2]={{0,1},{0,2},{0,3},{1,2},{1,3},{2,3}};
    const std::array<double,3>* p[4];
    for (int i=0;i<4;++i) {
        auto it=nmap.find(e.nodes[i]);
        if (it==nmap.end()) return 0.0;
        p[i]=&it->second;
    }
    double v1x=(*p[1])[0]-(*p[0])[0],v1y=(*p[1])[1]-(*p[0])[1],v1z=(*p[1])[2]-(*p[0])[2];
    double v2x=(*p[2])[0]-(*p[0])[0],v2y=(*p[2])[1]-(*p[0])[1],v2z=(*p[2])[2]-(*p[0])[2];
    double v3x=(*p[3])[0]-(*p[0])[0],v3y=(*p[3])[1]-(*p[0])[1],v3z=(*p[3])[2]-(*p[0])[2];
    double vol=(v1x*(v2y*v3z-v2z*v3y)-v1y*(v2x*v3z-v2z*v3x)+v1z*(v2x*v3y-v2y*v3x))/6.0;
    if (vol<=0.0) return vol;
    double maxE=0;
    for (auto& ed:eIdx) {
        auto& a=*p[ed[0]]; auto& b=*p[ed[1]];
        double dx=a[0]-b[0],dy=a[1]-b[1],dz=a[2]-b[2];
        maxE=std::max(maxE,std::sqrt(dx*dx+dy*dy+dz*dz));
    }
    return (maxE>1e-15)?6.0*vol/(maxE*maxE*maxE)*std::sqrt(2.0):0.0;
}

// ─────────────────────────────────────────────────────────────────────────────
// Quality check on Gmsh output
// ─────────────────────────────────────────────────────────────────────────────

static void reportQuality(const std::vector<MshNode>& nodes,
                           const std::vector<MshElem>& elems,
                           double warnThr, ConsoleOutput& console) {
    std::map<int,std::array<double,3>> nmap;
    for (auto& n : nodes) nmap[n.id]={n.x,n.y,n.z};

    double minJ=1e30, maxJ=-1e30, sumJ=0; int bad=0;
    for (auto& e : elems) {
        double jac=mshJac(nmap,e);
        minJ=std::min(minJ,jac); maxJ=std::max(maxJ,jac); sumJ+=jac;
        if (jac<warnThr) ++bad;
    }
    double avgJ = elems.empty()?0.0:sumJ/elems.size();
    auto fmt=[](double v){ std::ostringstream s; s<<v; return s.str(); };
    console.keyValue("Min scaled Jacobian", fmt(minJ));
    console.keyValue("Avg scaled Jacobian", fmt(avgJ));
    console.keyValue("Max scaled Jacobian", fmt(maxJ));
    if (bad>0) console.warning(std::to_string(bad)+" elements below warn_min_jac="+fmt(warnThr));
    else        console.success("All elements above quality threshold");
}

// ─────────────────────────────────────────────────────────────────────────────
// Raw line splice: remove old PID nodes/elements, insert new ones
// ─────────────────────────────────────────────────────────────────────────────

static int parseFirstInt(const std::string& s) {
    std::istringstream iss(s); int v=-1; iss>>v; return v;
}

// ⚠ 칸 폭을 **덱에서 받는다**. 예전에는 `%8d` 로 못 박아, `*KEYWORD I10=Y` 를 그대로 보존한
// 채 8칸 카드를 내보냈다 — LS-DYNA 는 그 줄을 10칸으로 읽으므로 노드 번호가 뭉개진다(실측:
// `2596    26` / `94    1172` 처럼 붙는다). 산출 덱이 확정적으로 깨지는데 rc=0 이었다.
static std::string fmtNode(const FinalNode& n, int fw) {
    const int rw = KooRemapper::realFieldWidth(fw);
    char buf[160];
    std::snprintf(buf,sizeof(buf),"%*d%*.8f%*.8f%*.8f", fw, n.id, rw, n.x, rw, n.y, rw, n.z);
    return buf;
}
static std::string fmtElem(const FinalElem& e, int pid, int fw) {
    // TET4 as degenerate HEX8: n0 n1 n2 n3 n3 n3 n3 n3
    char buf[160];
    std::snprintf(buf,sizeof(buf),"%*d%*d%*d%*d%*d%*d%*d%*d%*d%*d",
        fw, e.id, fw, pid,
        fw, e.nodes[0], fw, e.nodes[1], fw, e.nodes[2], fw, e.nodes[3],
        fw, e.nodes[3], fw, e.nodes[3], fw, e.nodes[3], fw, e.nodes[3]);
    return buf;
}

static bool spliceMesh(const std::string& modelPath,
                        const std::string& outputPath,
                        int pid,
                        const std::set<int>& removeNodes,
                        const std::set<int>& removeElems,
                        const std::vector<FinalNode>& newNodes,
                        const std::vector<FinalElem>& newElems,
                        const std::map<size_t, std::vector<std::array<int,3>>>& fieldEdits,
                        std::string& err,
                        const KooRemapper::Mesh::ElementVariant* inherit = nullptr,
                        const std::string& inheritKw = std::string()) {
    // `inherit` — 부모가 모두 같은 변형이면 그 꼴(키워드 inheritKw · 칸 폭 · 덧카드 원문 — 2026-12-04 · δ6a 설계 「권고대로 모두」). 새 사면체를 그
    //   키워드 블록에 두 줄 꼴(EID PID / N1-N8) + 덧카드로 쓴다. 지울 변형 카드는 정본 걸음(forEachElementCard)으로 덧카드 줄까지 지운다
    // `fieldEdits` — 주 덱 줄(0-기반) → 바꿀 칸들 {열, 폭, 새 절점 번호}. 재결속(11b)이 지울 절점을 가리키던 칸을
    // 같은 자리의 새 절점으로 바꾼다. 칸 폭 그대로 오른쪽에 붙여 쓰고 나머지 글자는 건드리지 않는다.
    // Buffer all input lines first (handles model==output case safely)
    std::vector<std::string> rawLines;
    {
        std::ifstream f(modelPath);
        if (!f.is_open()) { err="Cannot open model: "+modelPath; return false; }
        KooRemapper::yamlSkipBOM(f);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
        std::string line;
        while (std::getline(f, line)) {
            while (!line.empty()&&line.back()=='\r') line.pop_back();
            rawLines.push_back(line);
        }
    }
    for (const auto& [li, fields] : fieldEdits) {
        if (li >= rawLines.size()) { err = "재결속 칸이 덱 밖을 가리킨다(이 op 의 결함)"; return false; }
        std::string& ln = rawLines[li];
        for (const auto& f : fields) {
            const size_t col = (size_t)f[0], w = (size_t)f[1];
            if (ln.size() < col + w) ln.resize(col + w, ' ');
            char b[32];
            std::snprintf(b, sizeof(b), "%*d", f[1], f[2]);
            ln.replace(col, w, b);
        }
    }

    // 덱이 선언한 칸 폭을 따른다(표준 8 · `I10=Y` 10). 예전에는 8 로 못 박아 I10 덱을 깨뜨렸다.
    const int deckFw = KooRemapper::deckFieldWidth(rawLines);
    if (deckFw >= 20) {
        // long 포맷(20칸)은 노드·요소 말고도 `*PART`·`*SECTION` 카드까지 서식이 달라진다.
        // 반쯤 맞는 덱을 내보내는 대신 거절한다 — `ModelAssembler.cpp` 의 같은 자리와 같은 규약이다.
        err = "long 포맷 덱(*KEYWORD long=y)입니다 — meshfix 는 노드·요소를 다시 쓰므로 이 덱의"
              " 20칸 서식을 확정하지 못했습니다. 표준(8칸) 또는 i10 덱으로 주세요"
              " — 출력 파일을 쓰지 않았습니다: " + outputPath;
        return false;
    }

    // 원본 덱의 개행을 따른다. 위에서 리더가 CR 을 떼므로(그 자체는 옳다) 여기서 되붙이지 않으면
    // CRLF 덱이 조용히 LF 로 바뀐다 — 실사용 박스가 먼저 찾아 돌려준 결함이다(CRLF 0 / LF 2754).
    KooRemapper::DeckWriter out_w(outputPath, KooRemapper::deck_newline::detect(modelPath));
    if (!out_w.ok()) { err="Cannot write output: "+outputPath; return false; }
    std::ostream& out = out_w.stream();

    enum { NONE, IN_NODE, IN_ELEM } sec = NONE;
    bool insertedNew = false;

    auto flushNew = [&]() {
        if (insertedNew) return;
        insertedNew = true;
        out << "*NODE\n";
        for (auto& n : newNodes) out << fmtNode(n, deckFw) << "\n";
        if (inherit) {
            const int vfw = inherit->fw;
            out << inheritKw;
            if (vfw != deckFw) out << (vfw >= 20 ? " +" : vfw == 10 ? " %" : " -");
            out << "\n";
            for (auto& e : newElems) {
                char b1[64];
                std::snprintf(b1, sizeof(b1), "%*d%*d", vfw, e.id, vfw, pid);
                out << b1 << "\n";
                for (int k = 0; k < 8; ++k) { std::snprintf(b1, sizeof(b1), "%*d", vfw, e.nodes[k < 4 ? k : 3]); out << b1; }
                out << "\n";
                for (const auto& x : inherit->extra) out << x << "\n";
            }
            return;
        }
        out << "*ELEMENT_SOLID\n";
        for (auto& e : newElems) out << fmtElem(e, pid, deckFw) << "\n";
    };
    // 지울 변형 카드의 줄 전부(Card 1 · 절점 줄 · 덧카드) — 변형 블록은 이 표로만 지운다(아래 줄 걸음은 두 줄 카드만 안다)
    std::set<size_t> variantDrop;
    KooRemapper::forEachElementCard(rawLines, [&](const KooRemapper::ElementCardView& c) {
        if (!c.own || !c.keyword || !removeElems.count(c.eid) || !KooRemapper::gridVariantKeyword(*c.keyword)) return;
        for (size_t li : *c.own) variantDrop.insert(li);
    });
    bool inVariantBlock = false;

    // ⚠ 인덱스 순회다. `*ELEMENT_SOLID` 의 **2줄 포맷**(1줄 `eid pid`, 2줄 노드 목록)에서는
    // 카드 하나가 두 줄이므로 지울 때 둘을 **함께** 소비해야 한다.
    // 예전에는 줄마다 첫 정수를 EID 로 보고 지웠는데, 2줄 카드의 둘째 줄 첫 정수는 **노드 번호**다.
    // 그 노드 번호가 우연히 삭제 대상 EID 집합에 들어 있으면 **건드리지 말아야 할 파트의 노드 줄만**
    // 지워져 요소 카드가 헤더만 남는다 — 그 요소는 통째로 사라지는데 `info` 는 `[OK] Mesh is valid`
    // rc=0 을 낸다(재현: 2줄 포맷 2파트 덱에서 요소 28416 → 1908, PID 2 의 3개가 헤더만 남았다).
    // 같은 판정의 올바른 구현이 `cclip.cpp:802 cc_removeSolidElements` 에 이미 있다.
    auto wsTokCount = [](const std::string& ln) {
        std::istringstream iss(ln); long v; size_t n = 0;
        while (iss >> v) ++n;
        return n;
    };
    for (size_t li = 0; li < rawLines.size(); ++li) {
        const std::string& line = rawLines[li];
        // Keyword detection — 1열 규칙(리더와 같다 — 들여쓴 「  *END」 는 끝이 아니라 앞 블록의 데이터다 · 2026-11-08)
        std::string up;
        if (KooRemapper::deckscan::isKeywordLine(line)) {
            up = line;
            for (auto& c : up) c=(char)std::toupper((unsigned char)c);
        }

        if (!up.empty()) {
            if (up=="*END") {
                flushNew(); // ensure new data precedes *END
                sec=NONE;
                out << line << "\n";
                continue;
            }
            // 첫 칸이 절점 번호인 *NODE… 블록만 — *NODE_TRANSFORM 의 변환 번호 · *NODE_MERGE_SET 의 세트 번호는 절점이 아니다(2026-12-26)
            const std::string bare = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(line));
            bool isNode = KooRemapper::nodeRows(bare) != KooRemapper::NodeRows::Other && bare != "*NODE_RIGID_SURFACE";
            bool isElem = up.rfind("*ELEMENT_SOLID",0)==0;
            sec = isNode ? IN_NODE : isElem ? IN_ELEM : NONE;
            inVariantBlock = isElem && KooRemapper::gridVariantKeyword(line);
            out << line << "\n";
            continue;
        }

        // Comment
        if (!line.empty() && line[0]=='$') { out << line << "\n"; continue; }

        // Data
        if (sec==IN_NODE) {
            int nid = parseFirstInt(line);
            if (nid>0 && removeNodes.count(nid)) continue; // skip removed
        } else if (sec==IN_ELEM && inVariantBlock) {
            if (variantDrop.count(li)) continue;   // 지울 변형 카드의 줄(덧카드까지)
        } else if (sec==IN_ELEM) {
            // 토큰이 2개면 2줄 포맷의 **헤더**다(`eid pid`). 다음 데이터 줄이 노드 목록이므로
            // 지울 때도 남길 때도 두 줄을 함께 다룬다. 토큰이 6개 이상이면 1줄 포맷이다.
            const size_t ntok = wsTokCount(line);
            if (ntok == 2) {
                // 다음 데이터 줄(주석·빈 줄은 건너뛴다)을 찾는다
                size_t nodeLi = li + 1;
                while (nodeLi < rawLines.size()) {
                    const std::string& nx = rawLines[nodeLi];
                    size_t q = nx.find_first_not_of(" \t");
                    if (q == std::string::npos) { ++nodeLi; continue; }       // 빈 줄
                    if (nx[q] == '$') { ++nodeLi; continue; }                 // 주석
                    break;
                }
                const int eid = parseFirstInt(line);
                const bool drop = (eid > 0 && removeElems.count(eid) > 0);
                if (nodeLi < rawLines.size() && rawLines[nodeLi].find_first_not_of(" \t") != std::string::npos
                    && !KooRemapper::deckscan::isKeywordLine(rawLines[nodeLi])) {
                    // 헤더 + 노드 줄을 한 카드로 처리한다
                    if (!drop) { out << line << "\n"; out << rawLines[nodeLi] << "\n"; }
                    li = nodeLi;            // 노드 줄을 소비했다
                    continue;
                }
                // 노드 줄이 없다(파일 끝 또는 다음 키워드) — 헤더만 판정한다
                if (!drop) out << line << "\n";
                continue;
            }
            int eid = parseFirstInt(line);
            if (eid>0 && removeElems.count(eid)) continue; // skip removed
        }
        out << line << "\n";
    }

    // File had no *END
    if (!insertedNew) {
        flushNew();
        out << "*END\n";
    }
    return true;
}

// ─────────────────────────────────────────────────────────────────────────────
// Local patch re-meshing of bad elements (polish pass)
// Processes each connected component of bad elements as an independent patch,
// giving each patch simple corner-region topology that ClassifySurfaces handles.
// ─────────────────────────────────────────────────────────────────────────────

static bool polishMesh(
    std::vector<MshNode>& nodes,
    std::vector<MshElem>& elems,
    const std::string& gmshExe,
    const AnalysisResult& ar,
    const Cfg& cfg,
    const std::string& workDir,
    const std::string& stem,
    ConsoleOutput& console,
    std::string& limitErr) {   // gmsh 가 상한에 걸리면 그 말 — 부르는 쪽이 rc 1 로 멈춘다(B9)

    // TET4 face tables (indices into e.nodes[0..3])
    static const int GFW[4][3]={{0,2,1},{0,1,3},{1,2,3},{0,3,2}}; // outward winding
    static const int GFS[4][3]={{0,1,2},{0,1,3},{0,2,3},{1,2,3}}; // sorted for adjacency

    using FK3 = std::array<int,3>;
    bool anyImproved = false;

    // Helper: BFS expand a seed set by N rings using the given adjacency map
    auto bfsExpand = [&](std::set<int>& patchSet, int rings,
                          const std::map<FK3,std::vector<int>>& faceElems) {
        for (int ring=0; ring<rings; ++ring) {
            std::set<int> frontier;
            for (int idx : patchSet) {
                for (int fi=0;fi<4;++fi) {
                    FK3 key={elems[idx].nodes[GFS[fi][0]],
                             elems[idx].nodes[GFS[fi][1]],
                             elems[idx].nodes[GFS[fi][2]]};
                    std::sort(key.begin(),key.end());
                    auto it=faceElems.find(key); if (it==faceElems.end()) continue;
                    for (int ni:it->second) if (!patchSet.count(ni)) frontier.insert(ni);
                }
            }
            patchSet.insert(frontier.begin(),frontier.end());
        }
    };

    for (int iter = 0; iter < cfg.polishMaxIter; ++iter) {
        // Rebuild nmap each iteration
        std::map<int,std::array<double,3>> nmap;
        for (auto& n : nodes) nmap[n.id]={n.x,n.y,n.z};

        // Find bad elements
        std::vector<int> badIdx;
        for (int i=0; i<(int)elems.size(); ++i)
            if (mshJac(nmap,elems[i]) < cfg.polishJac) badIdx.push_back(i);
        if (badIdx.empty()) {
            if (anyImproved) console.success("Polish: no bad elements remaining");
            break;
        }
        console.keyValue("Polish iter "+std::to_string(iter+1)+" bad", std::to_string(badIdx.size()));

        // Build global face→elem adjacency
        std::map<FK3,std::vector<int>> faceElems;
        for (int i=0; i<(int)elems.size(); ++i)
            for (int fi=0;fi<4;++fi) {
                FK3 key={elems[i].nodes[GFS[fi][0]],elems[i].nodes[GFS[fi][1]],elems[i].nodes[GFS[fi][2]]};
                std::sort(key.begin(),key.end());
                faceElems[key].push_back(i);
            }

        // Find connected components of bad elements (BFS within bad set only).
        // Each component is a localized cluster (typically one corner of the mesh).
        std::vector<std::set<int>> components;
        {
            std::set<int> remaining(badIdx.begin(),badIdx.end());
            while (!remaining.empty()) {
                int start=*remaining.begin();
                std::set<int> comp;
                std::queue<int> q;
                q.push(start); comp.insert(start); remaining.erase(start);
                while (!q.empty()) {
                    int cur=q.front(); q.pop();
                    for (int fi=0;fi<4;++fi) {
                        FK3 key={elems[cur].nodes[GFS[fi][0]],
                                 elems[cur].nodes[GFS[fi][1]],
                                 elems[cur].nodes[GFS[fi][2]]};
                        std::sort(key.begin(),key.end());
                        auto it=faceElems.find(key); if(it==faceElems.end()) continue;
                        for (int ni:it->second)
                            if (remaining.count(ni)) { remaining.erase(ni); comp.insert(ni); q.push(ni); }
                    }
                }
                components.push_back(std::move(comp));
            }
        }
        console.keyValue("  Bad components", std::to_string(components.size()));

        // Global counters for new IDs (shared across all components in this iteration)
        int maxNid=0; for (auto& n:nodes) maxNid=std::max(maxNid,n.id);
        int maxEid=0; for (auto& e:elems) maxEid=std::max(maxEid,e.id);

        // Collected results from all successfully processed components
        struct CompResult {
            std::set<int>      removeElemIdx;
            std::set<int>      removableNodeIds;
            std::set<int>      bndNodeIds;    // boundary nodes — must NEVER be deleted
            std::vector<MshNode> newNodes;
            std::vector<MshElem> newElems;
        };
        std::vector<CompResult> results;
        std::set<int> claimedElems; // element indices already claimed by a patch
        int skippedOverlap = 0;

        double pLc = ar.lcMinEff * 0.7;
        double snapTol2 = ar.lcMinEff * ar.lcMinEff * 1e-6;

        for (int ci=0; ci<(int)components.size(); ++ci) {
            // BFS expand 2 rings from this component
            std::set<int> patchSet = components[ci];
            bfsExpand(patchSet, 2, faceElems);

            // Skip if patch covers entire mesh or overlaps already-claimed elements
            if (patchSet.size() >= elems.size()) continue;
            bool overlap=false;
            for (int idx:patchSet) if (claimedElems.count(idx)) { overlap=true; break; }
            if (overlap) { ++skippedOverlap; continue; }
            claimedElems.insert(patchSet.begin(),patchSet.end());

            // Collect patch node IDs
            std::set<int> patchNodeIds;
            for (int idx:patchSet) for (int i=0;i<4;++i) patchNodeIds.insert(elems[idx].nodes[i]);

            // Extract boundary faces (count=1 among patch elements)
            std::map<FK3,std::pair<int,std::array<int,3>>> faceMap;
            for (int idx:patchSet)
                for (int fi=0;fi<4;++fi) {
                    int n0=elems[idx].nodes[GFW[fi][0]];
                    int n1=elems[idx].nodes[GFW[fi][1]];
                    int n2=elems[idx].nodes[GFW[fi][2]];
                    FK3 key={n0,n1,n2}; std::sort(key.begin(),key.end());
                    auto& e=faceMap[key]; e.first++;
                    if (e.first==1) e.second={n0,n1,n2};
                }
            std::vector<std::array<int,3>> bndFaces;
            for (auto& [k,v]:faceMap) if (v.first==1) bndFaces.push_back(v.second);
            if (bndFaces.empty()) continue;

            std::set<int> bndNodeIds;
            for (auto& f:bndFaces) for (int ni:f) bndNodeIds.insert(ni);

            // Temp file names include iter+component index
            // `.kr_tmp_` 표지 — 플랫폼이 산출로 올리지 않는다(죽은 잡이 남겨도 · 2026-11-08)
            std::string tag=".kr_tmp_pol"+std::to_string(iter)+"_"+std::to_string(ci);
            auto pp=[&](const std::string& ext){
                return (fs::path(workDir)/(stem+tag+ext)).string();
            };
            std::string pStl=pp(".stl"),pGeo=pp(".geo"),pMsh=pp(".msh"),pLog=pp(".log");
            auto cleanup=[&](){ for (auto& p:{pStl,pGeo,pMsh,pLog}) { std::error_code ec; fs::remove(p,ec); } };

            // Write patch STL (no Mesh 2 → STL vertices remain boundary nodes)
            KooRemapper::deck_write::Tolerated tolPatch;   // 패치 쓰기 실패는 건너뜀으로 다룬다(L-18)
            bool patchOk = true;
            {
                std::ofstream stl(pStl);
                stl<<std::scientific<<"solid patch\n";
                for (auto& f:bndFaces) {
                    auto& p0=nmap[f[0]]; auto& p1=nmap[f[1]]; auto& p2=nmap[f[2]];
                    double ax=p1[0]-p0[0],ay=p1[1]-p0[1],az=p1[2]-p0[2];
                    double bx=p2[0]-p0[0],by=p2[1]-p0[1],bz=p2[2]-p0[2];
                    double nx=ay*bz-az*by,ny=az*bx-ax*bz,nz=ax*by-ay*bx;
                    double nl=std::sqrt(nx*nx+ny*ny+nz*nz);
                    if (nl>1e-15){nx/=nl;ny/=nl;nz/=nl;}
                    stl<<"  facet normal "<<nx<<" "<<ny<<" "<<nz<<"\n    outer loop\n"
                       <<"      vertex "<<p0[0]<<" "<<p0[1]<<" "<<p0[2]<<"\n"
                       <<"      vertex "<<p1[0]<<" "<<p1[1]<<" "<<p1[2]<<"\n"
                       <<"      vertex "<<p2[0]<<" "<<p2[1]<<" "<<p2[2]<<"\n"
                       <<"    endloop\n  endfacet\n";
                }
                stl<<"endsolid patch\n";
                patchOk = KooRemapper::deck_write::finish(stl, pStl) && patchOk;   // 잘린 패치를 gmsh 에 넘기지 않는다(L-18)
            }

            // Write patch geo: serial Delaunay, finer lc, no size field
            {
                std::ofstream geo(pGeo);
                geo<<std::scientific;
                geo<<"Merge \""<<fwdSlash(pStl)<<"\";\n";
                geo<<"ClassifySurfaces{40*Pi/180, 1, 1, Pi/2};\n";
                geo<<"CreateGeometry;\n";
                geo<<"s() = Surface{:};\n";
                geo<<"sl = newsl; Surface Loop(sl) = {s()};\n";
                geo<<"v  = newv;  Volume(v) = {sl};\n\n";
                geo<<"Mesh.CharacteristicLengthMin = "<<pLc<<";\n";
                geo<<"Mesh.CharacteristicLengthMax = "<<ar.lcMaxEff<<";\n";
                geo<<"Mesh.CharacteristicLengthExtendFromBoundary = 1;\n";
                // Serial Delaunay avoids HXT parallel face-partitioning failure
                geo<<"Mesh.Algorithm3D = 1;\n";
                geo<<"Mesh.MaxNumThreads2D = 1;\n";
                geo<<"Mesh.MaxNumThreads3D = 1;\n";
                geo<<"Mesh.OptimizeThreshold = 0.5;\n";
                geo<<"Mesh.Optimize = 1;\n";
                geo<<"Mesh.OptimizeNetgen = 1;\n";
                geo<<"Mesh.MshFileVersion = 2.2;\n\n";
                geo<<"Mesh 3;\n";
                for (int p=0;p<cfg.optimizePasses;++p) geo<<"OptimizeMesh \"Netgen\";\n";
                geo<<"Save \""<<fwdSlash(pMsh)<<"\";\n";
                patchOk = KooRemapper::deck_write::finish(geo, pGeo) && patchOk;
            }
            if (!patchOk) {   // 패치 하나를 못 쓴 것은 gmsh 실패와 같이 건너뛴다 — 기록은 견딘다(`tolPatch`)
                cleanup(); continue;
            }

            // Run Gmsh
            std::string gerr;
            GmshStop gstop = GmshStop::None;
            if (!runGmsh(gmshExe,pGeo,pMsh,pLog,gerr,cfg.gmshTimeoutS,cfg.gmshLogMaxMb,gstop)) {
                cleanup();
                // 상한에 걸리면 덩어리를 건너뛰지 않고 polish 를 멈춘다 — 덩어리마다 상한까지 돌면 끝이 없다(B9)
                if (gstop != GmshStop::None) {
                    const size_t at = gerr.find(". See log: ");   // 그 로그는 방금 지웠다
                    limitErr = (at == std::string::npos ? gerr : gerr.substr(0, at)) + "(polish 덩어리 " +
                               std::to_string(iter) + "_" + std::to_string(ci) + ")";
                    return anyImproved;
                }
                continue; // skip silently; Gmsh warns are common for small patches
            }

            // Parse
            std::vector<MshNode> pNodes;
            std::vector<MshElem> pElems;
            if (!parseMsh2(pMsh,pNodes,pElems,gerr)) {
                cleanup(); continue;
            }

            // Quality gate: accept only if BOTH criteria improve:
            // 1. Min Jac of patch must not regress (pMinJ >= origMinJ * 0.95)
            // 2. Bad-element count within patch must decrease
            //    (remeshing at corners often raises min Jac but adds many more
            //    elements still below warn_min_jac — reject those)
            std::map<int,std::array<double,3>> pNmap;
            for (auto& n:pNodes) pNmap[n.id]={n.x,n.y,n.z};
            double origMinJ=1e30; int origBad=0;
            for (int idx:patchSet) {
                double j=mshJac(nmap,elems[idx]);
                origMinJ=std::min(origMinJ,j);
                if (j<cfg.warnMinJac) ++origBad;
            }
            double pMinJ=1e30; int newBad=0;
            for (auto& e:pElems) {
                double j=mshJac(pNmap,e);
                pMinJ=std::min(pMinJ,j);
                if (j<cfg.warnMinJac) ++newBad;
            }
            if (pMinJ < origMinJ*0.95 || newBad >= origBad) { cleanup(); continue; }

            // Node matching: patch boundary nodes → existing global IDs by coordinate
            std::map<std::string,int> bndCoordMap;
            for (int nid:bndNodeIds) {
                auto& p=nmap[nid];
                char buf[96]; std::snprintf(buf,sizeof(buf),"%.6e %.6e %.6e",p[0],p[1],p[2]);
                bndCoordMap[buf]=nid;
            }
            std::vector<std::pair<int,std::array<double,3>>> bndList;
            bndList.reserve(bndNodeIds.size());
            for (int nid:bndNodeIds) bndList.push_back({nid,nmap[nid]});

            std::map<int,int> pToGlobal;
            CompResult res;
            for (auto& pn:pNodes) {
                char buf[96]; std::snprintf(buf,sizeof(buf),"%.6e %.6e %.6e",pn.x,pn.y,pn.z);
                auto it=bndCoordMap.find(buf);
                if (it!=bndCoordMap.end()) { pToGlobal[pn.id]=it->second; continue; }
                int bestId=-1; double bestD2=snapTol2;
                for (auto& [nid,bp]:bndList) {
                    double dx=pn.x-bp[0],dy=pn.y-bp[1],dz=pn.z-bp[2];
                    double d2=dx*dx+dy*dy+dz*dz;
                    if (d2<bestD2){bestD2=d2;bestId=nid;}
                }
                if (bestId>=0) { pToGlobal[pn.id]=bestId; }
                else { int newId=++maxNid; pToGlobal[pn.id]=newId; res.newNodes.push_back({newId,pn.x,pn.y,pn.z}); }
            }
            for (auto& pe:pElems) {
                MshElem ne; ne.id=++maxEid; bool ok=true;
                for (int i=0;i<4;++i) {
                    auto it=pToGlobal.find(pe.nodes[i]);
                    if (it==pToGlobal.end()){ok=false;break;}
                    ne.nodes[i]=it->second;
                }
                if (ok) res.newElems.push_back(ne);
            }
            res.removeElemIdx    = patchSet;
            res.removableNodeIds = patchNodeIds;
            res.bndNodeIds       = bndNodeIds;
            results.push_back(std::move(res));
            cleanup();
            {
                std::ostringstream s;
                s<<"  Comp "<<ci<<": Jac "<<origMinJ<<" → "<<pMinJ
                 <<" ("<<patchSet.size()<<" elems)";
                console.println(s.str());
            }
        }

        {
            std::ostringstream s;
            s<<results.size()<<"/"<<components.size();
            if (skippedOverlap>0) s<<" ("<<skippedOverlap<<" overlap-skipped)";
            console.keyValue("  Patches improved", s.str());
        }
        if (results.empty()) break; // no component succeeded

        // Apply all results.
        // Boundary nodes of any accepted component must be preserved — they're
        // referenced by both the new patch elements and the surrounding non-patch
        // elements.  Interior-only nodes (in patchNodeIds but NOT in any bndNodeIds)
        // are safe to remove once no non-patch element references them.
        std::set<int> allRemoveElemIdx;
        std::set<int> allPatchNodes;    // candidate for removal (all patch nodes)
        std::set<int> allBndNodes;     // protected: boundary of any accepted component
        for (auto& r:results) {
            allRemoveElemIdx.insert(r.removeElemIdx.begin(), r.removeElemIdx.end());
            allPatchNodes.insert(r.removableNodeIds.begin(), r.removableNodeIds.end());
            allBndNodes.insert(r.bndNodeIds.begin(), r.bndNodeIds.end());
        }

        // Remove patch elements (descending index to preserve remaining indices)
        {
            std::vector<int> pv(allRemoveElemIdx.begin(),allRemoveElemIdx.end());
            std::sort(pv.begin(),pv.end(),[](int a,int b){return a>b;});
            for (int idx:pv) elems.erase(elems.begin()+idx);
        }
        // Remove orphaned interior patch nodes only:
        // - must be in allPatchNodes (was inside a patch)
        // - must NOT be in allBndNodes (not a shared boundary node)
        // - must NOT be referenced by any remaining (non-patch) element
        {
            std::set<int> usedAfter;
            for (auto& e:elems) for (int i=0;i<4;++i) usedAfter.insert(e.nodes[i]);
            nodes.erase(std::remove_if(nodes.begin(),nodes.end(),
                [&](const MshNode& n){
                    return allPatchNodes.count(n.id)
                        && !allBndNodes.count(n.id)
                        && !usedAfter.count(n.id);
                }), nodes.end());
        }
        // Insert new nodes and elements from all components
        for (auto& r:results) {
            for (auto& n:r.newNodes) nodes.push_back(n);
            for (auto& e:r.newElems) elems.push_back(e);
        }
        anyImproved = true;
    }
    return anyImproved;
}

} // anonymous namespace

// ─────────────────────────────────────────────────────────────────────────────
// Public entry point
// ─────────────────────────────────────────────────────────────────────────────

int runMeshFix(const char* configPath, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(std::string(configPath), tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("meshfix", tabLine));
            return 1;
        }
    }
    Timer timer; timer.start();

    // 1. Config
    Cfg cfg;
    std::string err;
    if (!readConfig(configPath, cfg, err)) {
        for (const auto& w : cfg.warnings) console.warning(w);   // 멈추기 전에 모은 모르는 키 경고부터(D12 · 2026-12-04)
        console.error("Config: "+err);
        return 1;
    }
    for (const auto& w : cfg.warnings) console.warning(w);   // D12 — 모르는 키(rc 그대로)

    // YAML 안의 상대 경로 = 그 YAML 폴더 기준 (§3.1(a), 다른 op 과 같은 규칙).
    // 예전엔 meshfix 만 작업 폴더 기준이라 'meshfix cfg/mf.yaml' 의 '../data/box.k' 를 열지 못했다.
    {
        std::string cfgPath(configPath);
        std::string configDir;
        size_t lastSlash = cfgPath.find_last_of("/\\");
        if (lastSlash != std::string::npos) configDir = cfgPath.substr(0, lastSlash);
        cfg.model  = KooRemapper::yamlResolvePath(configDir, cfg.model);
        cfg.output = KooRemapper::yamlResolvePath(configDir, cfg.output);
    }

    // Temp paths alongside output — use fs::path for native separator consistency
    // gmsh 는 .geo 안 Merge/Save 의 상대 경로를 '.geo 파일이 있는 폴더' 기준으로 푸는다 —
    // 그래서 outDir 이 상대 경로면 Save 가 'sub/sub/x.msh' 로 두 번 붙어 'Unable to open file' 로 끝났다
    // (output 에 폴더가 붙은 설정은 전부 그랬다). 임시 파일 자리를 절대 경로로 고정한다.
    fs::path outDir = fs::path(cfg.output).parent_path();
    if (outDir.empty()) outDir = fs::path(".");
    {
        std::error_code oec;
        fs::path abs = fs::absolute(outDir, oec);
        if (!oec) outDir = abs.lexically_normal();
    }
    std::string stem = fs::path(cfg.output).stem().string();
    // .geo 문자열에는 " 를 escape 할 방법이 없다 — 임시 파일 이름에서만 뺀다(출력 이름은 그대로)
    for (auto& c : stem) if (c == '"') c = '_';
    auto tempPath = [&](const std::string& ext) {
        return (outDir / (stem + ".kr_tmp_mf" + ext)).string();   // `.kr_tmp_` 표지 — 플랫폼이 산출로 올리지 않는다(2026-11-08)
    };
    std::string stlPath = tempPath(".stl");
    std::string geoPath = tempPath(".geo");
    std::string mshPath = tempPath(".msh");
    std::string logPath = tempPath(".log");
    // 살펴보라고 남기는 이름(gmsh · 그 산출 읽기가 실패하면) — 표지 없는 `<줄기>__mf.*`(표지 앞 이름). 플랫폼이 산출로 올려 사람이
    // 받아 본다(마지막 검토 — 표지를 붙인 뒤 남긴 파일이 세션에 안 올라갔고 말은 표지 이름을 댔다)
    auto keptPath = [&](const std::string& ext) { return (outDir / (stem + "__mf" + ext)).string(); };
    // ★쓰기 관문(2026-11-07 · output_guard) — 산출 · 임시 파일(쓴 뒤 지운다)이 설정 · 모델 · 그 인클루드와 같은 파일이면 gmsh 를
    //   돌리기 전에 거절한다. 예전엔 output == model 이면 쓰기 뒤 재검사가 실패할 때 「산출을 지웠다」며 **모델을 지웠다**.
    //   `preview` 는 아무것도 쓰지 않는다
    std::vector<std::string> guardWrites{cfg.output, stlPath, geoPath, mshPath, logPath, keptPath(".stl"), keptPath(".geo"),
                                         keptPath(".msh"), keptPath(".log")};
#ifdef _WIN32
    guardWrites.push_back(logPath + ".bat");   // gmsh 를 돌리는 배치 파일(`runGmsh` — 쓴 뒤 지운다) · 3차 4판 L-13(Windows 에서 못 쟀다)
#endif
    if (!cfg.preview &&
        KooRemapper::output_guard::refuse("meshfix", guardWrites, KooRemapper::output_guard::configAndModel(configPath, cfg.model), console))
        return 1;
    // ★polish 의 임시 파일 `<줄기>.kr_tmp_pol<회차>_<덩어리>.{stl,geo,msh,log}`(Windows 는 `.log.bat` 도 — 쓴 뒤 지운다)은 회차 · 덩어리 수가
    //   gmsh 를 돌려 봐야 정해진다 — 그 꼴의 이름을 가진 입력(모델 · 인클루드 · 설정)이 산출 폴더에 있으면 쓰기 전에 거절한다(2026-11-07)
    if (!cfg.preview && cfg.polish) {
        auto polishTemp = [&](const std::string& name) {
            const std::string head = stem + ".kr_tmp_pol";
            if (name.compare(0, head.size(), head) != 0) return false;
            size_t i = head.size();
            auto digits = [&]() { const size_t a = i; while (i < name.size() && std::isdigit((unsigned char)name[i])) ++i; return i > a; };
            if (!digits() || i >= name.size() || name[i++] != '_' || !digits()) return false;
            const std::string ext = name.substr(i);
            for (const char* e : {".stl", ".geo", ".msh", ".log", ".log.bat"})
                if (ext == e) return true;
            return false;
        };
        for (const auto& in : KooRemapper::output_guard::configAndModel(configPath, cfg.model)) {
            const fs::path ip(in.path);
            const std::string dir = ip.parent_path().empty() ? std::string(".") : ip.parent_path().string();
            if (!polishTemp(ip.filename().string()) || !KooRemapper::include_closure::sameFile(dir, outDir.string())) continue;
            console.error("[meshfix] polish 의 임시 파일 이름(" + stem + ".kr_tmp_pol<회차>_<덩어리>.stl · .geo · .msh · .log)이 읽는 파일 「" +
                          in.path + "」(" + in.role + ") 과 같은 꼴이다 — polish 가 그 파일을 덮고 지운다(아무 파일도 쓰지 않았다)");
            console.info("[meshfix] output 이름(줄기)을 바꾸거나 그 입력의 이름을 바꿔라");
            return 1;
        }
    }

    // 2. Gmsh — `preview` 는 gmsh 를 돌리지 않으므로 찾지도 않는다
    std::string gmshVer;
    std::string gmshExe = cfg.preview ? std::string("(preview — 쓰지 않는다)") : findGmshExe(&gmshVer);
    if (gmshExe.empty()) {
        console.error("Gmsh not found — set KOOREMAPPER_GMSH, or place gmsh(.exe) in gmsh/ or gmsh-<ver>/[bin/] next to KooRemapper, or put gmsh on PATH (Linux also checks /opt/gmsh-*/bin/gmsh)");
        // 무엇을 보고 왜 물렸는지 말한다 — "not found" 만 내면 gmsh 가 PATH 에 있는데도 그
        // 메시지가 나와 사람이 한참 헤맨다(깨진 래퍼가 정확히 그 상황이다).
        for (const auto& r : g_gmshRejected) console.println("  건너뛴 후보: " + r);
        return 1;
    }
    console.keyValue("Gmsh", gmshExe + (gmshVer.empty() ? "" : "  (v" + gmshVer + ")"));
    for (const auto& r : g_gmshRejected) console.println("  건너뛴 후보: " + r);

    // 3. Load model
    console.info("Loading: " + cfg.model);
    KooRemapper::include_closure::FlatDeck solved;   // 번호를 `&변수` · `<식>` 으로 적은 절점 · 요소도 읽는다(2026-12-28 — 예전엔 그 줄을 잃은 덱을 rc 0 으로 냈다)
    {
        std::string why;
        if (!solved.makeSolvedMesh(cfg.model, why)) { console.error(why + " — 출력 파일을 쓰지 않았습니다"); return 1; }
        if (solved.active()) cfg.model = solved.path();
    }
    // 인클루드 닫힘을 읽어 그 안의 노드·요소 번호까지 센다(2026-10-16) — 주 덱과 같은 리더로, 못 본 자리만 말한다.
    // ⚠ 이 op 은 원문을 들지 않는다(700MB 덱 — `IncludeScan.h` scanFile 머리말). 그래서 인클루드가 **있을 때만**
    //   주 덱 줄을 담는다 — 흘려 읽는 `scanFile` 로 먼저 보고, 인클루드 없는 흔한 덱은 예전처럼 한 번만 읽는다.
    if (KooRemapper::include_scan::scanFile(cfg.model).count > 0) {
        std::vector<std::string> mainLines;
        std::ifstream mf(cfg.model);
        for (std::string ln; std::getline(mf, ln);) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            mainLines.push_back(ln);
        }
        const auto incl = KooRemapper::include_closure::readScan(cfg.model, mainLines);
        KooRemapper::ids::warnGaps(console, incl, "그 안의 노드·요소 번호와 겹쳐 발급할 수 있습니다");
        const auto rm = KooRemapper::include_closure::readerMax(mainLines, incl);
        KooRemapper::ids::warnUnsure(console, rm.unsure);
        cfg.idFloorNode = rm.node;
        cfg.idFloorElem = rm.elem;
    }
    // 주 덱의 스칼라 절점(`*NODE_SCALAR` — 리더가 담지 않는다) 번호 위로도 낸다 — 번호는 `*NODE` 와 겹치면 안 된다(셋째 묶음)
    cfg.idFloorNode = std::max(cfg.idFloorNode, KooRemapper::scalarNodeMaxIdFile(cfg.model));
    KFileReader reader;
    Mesh mesh = reader.readFile(cfg.model);
    // 부모가 모두 같은 변형이면 다시 짠 사면체가 물려받는 꼴(아래 ★ · 2026-12-04)
    KooRemapper::Mesh::ElementVariant mfInherit;
    std::string mfInheritKw;
    bool mfHasInherit = false;
    if (mesh.getNodeCount() == 0) {
        console.error("Load failed or empty mesh: " + cfg.model); return 1;
    }
    if (!mesh.readerLostElements.empty()) {   // DF-14(2026-12-23) — 예전엔 잃은 사면체를 뺀 겉면으로 다시 짰다(rc 0)
        console.error("입력 덱의 " + mesh.readerLossText() + " — 이대로 다시 짜면 그 요소가 빠진 겉면으로 짠다. " + mesh.readerLossAdvice() +
                      " — 출력 파일을 쓰지 않았습니다: " + cfg.model);
        return 1;
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(mesh); !w.empty()) console.warning(w);
    {
        int cnt=0;
        for (auto& [eid,e] : mesh.elements) if (e.partId==cfg.pid&&isTet4(e)) ++cnt;
        if (cnt==0) {
            console.error("No TET4 elements for PID "+std::to_string(cfg.pid)); return 1;
        }
        console.keyValue("PID "+std::to_string(cfg.pid)+" TET4", std::to_string(cnt));
        // ★그 파트에 옵션 변형 요소(`*ELEMENT_SOLID_ORTHO` · `_DOF` … — 2026-12-04 · D17 부터 리더가 읽는다)가 있으면 다시 짜지 않는다 —
        //   새 사면체에 덧카드(ORTHO 재질 방향 · DOF 스칼라 절점)를 물려줄 규칙이 아직 없고, 이 op 의 줄 쓰기는 두 줄 카드만 알아 그 카드의
        //   덧줄을 고아로 남긴다. 예전엔 리더가 그 요소를 읽지 않아 다시 짠 사면체와 옛 변형 요소가 겹친 덱이 나갔다
        // ★부모가 모두 같은 변형(키워드 · 칸 폭 · 덧카드 원문)이면 다시 짠 사면체가 물려받는다(2026-12-04 · δ6a 설계 「권고대로 모두」 — restack ·
        //   merge 와 같은 규칙). 솔리드 변형만 · 절점 수 옵션(2차)은 아니다 · 변환 옵션은 사면체 것(`_TET4TOTET10`)만. ORTHO 는 D 가 영벡터
        //   (A1 = BETA 각)여도 덧카드 원문 그대로 물려준다(2026-12-05 · 사용자 결정 「둘 다 물려준다」 — 그 전엔 rc 1). 아니면 예전처럼 거절
        size_t nv = 0, plain = 0;
        int firstV = 0;
        std::string why;
        for (auto& [eid,e] : mesh.elements) {
            if (e.partId != cfg.pid) continue;
            const auto* v = mesh.variantOf(eid);
            if (!v) { ++plain; continue; }
            if (!nv++) { firstV = eid; continue; }
            const auto* r = mesh.variantOf(firstV);
            if (v->kw != r->kw || v->fw != r->fw) why = "부모의 키워드가 하나가 아니다";
            else if (v->extra != r->extra && why.empty()) why = "부모마다 덧카드가 다르다(ORTHO 의 A · D · DOF 의 NS …)";
        }
        if (nv > 0 && why.empty()) {
            const auto* r = mesh.variantOf(firstV);
            const std::string kw = mesh.variantKeywords[static_cast<size_t>(r->kw)];
            const KooRemapper::ElementKeywordInfo vi = KooRemapper::parseElementKeyword(kw);
            if (plain > 0) why = kw + " 요소 " + std::to_string(nv) + " 개가 맨 요소 " + std::to_string(plain) + " 개와 섞였다";
            else if (vi.family != KooRemapper::ElemFamily::SOLID || vi.optionNodes > 0) why = kw + " — 2차 · 셸 변형은 새 사면체에 물려주지 않는다";
            else if (vi.conversion && ("_" + kw + "_").find("_TET4TOTET10_") == std::string::npos) why = kw + " — 새 요소는 사면체다";
        }
        if (nv > 0 && !why.empty()) {
            console.error("PID " + std::to_string(cfg.pid) + " 의 옵션 변형 요소 " + std::to_string(nv) + "개(첫 EID " + std::to_string(firstV) +
                          ")를 다시 짠 요소에 물려줄 수 없다 — " + why + "(부모가 모두 같은 키워드 · 덧카드일 때만 물려준다 · 2026-12-04) — "
                          "출력 파일을 쓰지 않았습니다");
            return 1;
        }
        if (nv > 0) { mfInherit = *mesh.variantOf(firstV); mfInheritKw = mesh.variantKeywords[static_cast<size_t>(mfInherit.kw)]; mfHasInherit = true; }
    }
    // ★지울 사면체를 가리키는 카드(2026-12-05 · δ8b · 사용자 결정 K2 · K3 (가)) — 이 op 은 그 파트의 TET4 를 모두 지우고 새 번호로 다시 짜는데
    //   그 요소를 가리키는 카드(`*SET_SOLID` · `*DATABASE_HISTORY_SOLID` · `*INITIAL_STRESS_SOLID` …)를 원문 그대로 실어 없는 요소를 가리키는 덱을
    //   rc 0 · 경고 없이 냈다(`info --strict` 도 못 잡았다). 이제 그런 카드가 있으면 gmsh 를 돌리기 전에 쓰지 않는다(rc 1) — 목록(키워드 · 줄 ·
    //   수 · 앞의 번호 몇). 정본 idrefs 가 칸 뜻을 단정하지 못한 솔리드 블록(`_GENERATE` · 이력 `_ID` · 초기 변형률 …)도 거절한다(이월 적용과
    //   같은 규칙). 절점 참조는 아래 재결속이 본다
    {
        std::set<int> dropTets;
        for (const auto& [eid, e] : mesh.elements)
            if (e.partId == cfg.pid && isTet4(e)) dropTets.insert(eid);
        const auto refs = KooRemapper::elemrefs::scanDeck(cfg.model, dropTets, KooRemapper::idrefs::ElemFamily::Solid);
        if (refs.any()) {
            console.error("다시 짜면 지울 PID " + std::to_string(cfg.pid) + " 의 사면체(" + std::to_string(dropTets.size()) +
                          " 개)를 가리키는 카드가 있다 — 그대로 쓰면 없는 요소를 가리킨다. 출력 파일을 쓰지 않았습니다");
            size_t shown = 0;
            for (const auto& b : refs.blocks) {
                if (shown++ >= 20) { console.println("  · 그 밖 " + std::to_string(refs.blocks.size() - 20) + " 블록"); break; }
                console.println("  · " + KooRemapper::elemrefs::describe(b));
            }
            if (refs.unresolvedBlocks > 0) {
                std::string kws;
                for (const auto& kw : refs.unresolvedKeywords) kws += (kws.empty() ? "" : " · ") + kw;
                console.println("  · 칸 뜻을 단정하지 못한 솔리드 블록 " + std::to_string(refs.unresolvedBlocks) + " 개(" + kws +
                                ") — 지울 사면체를 가리키지 않는다고 증명할 수 없다");
            }
            console.println("  · 그 카드를 남는 요소 · 다른 세트로 옮기거나 지운 뒤 다시 돌린다");
            return 1;
        }
    }
    if (cfg.preview) return previewReferences(cfg, mesh, console);

    // 4. Analyze
    console.header("Mesh Analysis");
    AnalysisResult ar = analyzePart(mesh, cfg.pid, cfg);
    {
        std::ostringstream s;
        s << ar.nodeCount << " nodes / " << ar.elemCount << " elements";
        console.println("  " + s.str());
    }
    {
        std::ostringstream s;
        s << "edge min/avg/max: " << ar.edgeMin << " / " << ar.edgeAvg << " / " << ar.edgeMax;
        console.println("  " + s.str());
    }
    {
        std::ostringstream s; s << "lc_min=" << ar.lcMinEff << "  lc_max=" << ar.lcMaxEff;
        console.println("  " + s.str());
    }
    if (ar.thinDim > 0) {
        std::ostringstream s; s << ar.thinDim << " (thin solid → " << cfg.minLayersThin << " layers)";
        console.warning("Thin dimension: " + s.str());
    }
    if (cfg.adaptive && !ar.geomThin)
        console.println("  Adaptive: MathEval dist-to-bbox-corners (8 corners)");
    else if (ar.thinFieldOk)
        console.println("  Adaptive: MathEval in-plane corners (thin mode, 4 corners)");
    else if (cfg.adaptive && ar.geomThin)
        console.println("  Adaptive: off (thin, surface ≈ lc_target — uniform is best)");
    if (ar.badElemCount > 0)
        console.warning("Input bad-Jac (J<0.15): " + std::to_string(ar.badElemCount));


    // gmsh 앞 단계(STL · 다듬기 · 쪼개기 · .geo)에서 멈추면 이 실행의 임시 파일을 치운다(3차 4판 L-20 — 예전엔 `.kr_tmp_mf.*` 가 숨은 채
    // 남았다). gmsh 가 실패한 뒤에는 살펴보라고 보이는 이름(`<줄기>__mf.*`)으로 남긴다(아래 `keepForInspection`)
    auto failBeforeGmsh = [&](const std::string& e) {
        console.error(e);
        for (const auto& p : {stlPath, geoPath, mshPath, logPath}) { std::error_code ec; fs::remove(p, ec); }
        return 1;
    };
    // 5. STL
    console.info("Extracting boundary surface...");
    int stlFaces = 0;
    if (!extractSTL(mesh, cfg.pid, stlPath, err, &stlFaces)) return failBeforeGmsh(err);
    console.keyValue("STL faces (after filter)", std::to_string(stlFaces));

    // 5b. Laplacian smoothing — micro-chamfer at 90° feature edges
    if (cfg.smoothSurface > 0) {
        if (!smoothSTLFile(stlPath, cfg.smoothSurface, err)) return failBeforeGmsh(err);
        console.keyValue("STL smooth steps", std::to_string(cfg.smoothSurface));
    }

    // 5c. Surface subdivision — refine_surface:-1 auto, 0=off, N=explicit
    int refineLevels = (cfg.refineSurface >= 0) ? cfg.refineSurface : ar.autoRefineSurface;
    if (refineLevels > 0) {
        if (cfg.refineSurface < 0)
            console.keyValue("Auto refine_surface", std::to_string(refineLevels) + " levels");
        if (!subdivideSTLFile(stlPath, refineLevels, err)) return failBeforeGmsh(err);
        int refinedFaces = 0;
        {
            std::ifstream stlf(stlPath); std::string ln;
            while(std::getline(stlf,ln)) {
                size_t p=ln.find_first_not_of(" \t\r\n");
                if(p!=std::string::npos && ln.compare(p,6,"facet ")==0) ++refinedFaces;
            }
        }
        console.keyValue("STL faces (after subdivision)", std::to_string(refinedFaces));
    }

    // 6. Geo script
    if (!writeGeoScript(geoPath, stlPath, mshPath, ar, cfg, err)) return failBeforeGmsh(err);

    // 실패하면 임시 파일을 지우지 않고 살펴보라고 남긴다 — 있는 것만 보이는 이름(`<줄기>__mf.*`)으로 바꾸고 말(`msg`)의 임시 경로도 그
    // 이름으로 고친다. 바꾸지 못하면 임시 이름 그대로 남기고 그렇다고 말한다. 남긴 것 [(임시 이름, 남긴 이름)]을 돌려준다
    auto keepForInspection = [&](std::string& msg) {
        std::vector<std::pair<std::string, std::string>> kept;
        for (const char* ext : {".stl", ".geo", ".msh", ".log"}) {
            const std::string from = tempPath(ext), to = keptPath(ext);
            std::error_code ec;
            if (!fs::exists(from, ec)) continue;
            fs::rename(from, to, ec);
            if (!ec)
                for (size_t p = msg.find(from); p != std::string::npos; p = msg.find(from, p + to.size())) msg.replace(p, from.size(), to);
            kept.emplace_back(from, ec ? from : to);
        }
        // 남긴 .geo 가 남긴 이름을 읽고 쓰게 고친다(Merge · Save — 그대로 gmsh 로 다시 돌려 볼 수 있다 · 표지 앞처럼)
        for (const auto& k : kept) {
            if (k.first != tempPath(".geo") || k.second == k.first) continue;
            std::string g;
            {
                std::ifstream in(k.second, std::ios::binary);
                std::ostringstream ss;
                ss << in.rdbuf();
                g = ss.str();
            }
            for (const char* ext : {".stl", ".msh"}) {
                const std::string a = fwdSlash(tempPath(ext)), b = fwdSlash(keptPath(ext));
                for (size_t p = g.find(a); p != std::string::npos; p = g.find(a, p + b.size())) g.replace(p, a.size(), b);
            }
            std::ofstream out(k.second, std::ios::binary | std::ios::trunc);
            out << g;
            out.flush();
            if (!out) console.warning("[meshfix] 남긴 " + k.second + " 의 경로를 남긴 이름으로 고쳐 쓰지 못했다 — 그 .geo 는 잘렸을 수 있다");
        }
        return kept;
    };
    auto printKept = [&](const std::vector<std::pair<std::string, std::string>>& kept) {
        console.println("  Temp files kept for inspection:");
        for (const auto& k : kept)
            console.println("    " + k.second + (k.second == k.first ? "  (보이는 이름으로 바꾸지 못해 임시 이름 그대로다)" : ""));
    };

    // 7. Gmsh
    console.info("Running Gmsh (" + cfg.algorithm + ")...");
    console.println("  geo: " + geoPath);
    console.println("  stl: " + stlPath);
    GmshStop gstop = GmshStop::None;
    if (!runGmsh(gmshExe, geoPath, mshPath, logPath, err, cfg.gmshTimeoutS, cfg.gmshLogMaxMb, gstop)) {
        // Do NOT delete temp files on failure so user can inspect — 보이는 이름으로 남기고 말도 그 이름을 댄다
        const auto kept = keepForInspection(err);
        console.error(err);
        // Print log (kept for diagnosis) — 끝 100 줄만(B9 — 상한까지 찬 로그를 화면에 다 쏟지 않는다 · 전체는 남긴 파일에)
        std::string logAt = logPath;
        for (const auto& k : kept) if (k.first == logPath) logAt = k.second;
        // ★줄 수만이 아니라 바이트로도 자른다(2026-12-04 · 리뷰) — 줄바꿈 없이 쏟는 출력(\r 진행 표시 · 한 줄 수 MB)은 「끝 100 줄」 이
        //   통째로 화면에 찍혔다. 끝 100 줄 · 합 16 KiB 까지만 찍고, 한 줄이 그보다 길면 그 줄의 끝 16 KiB 만(앞은 생략이라 적는다)
        const size_t kTailLines = 100, kTailBytes = 16 * 1024;
        std::ifstream logF(logAt, std::ios::binary);
        std::deque<std::string> tail;
        size_t tailBytes = 0, logLines = 0;
        unsigned long long logSize = 0;
        {
            std::string cur;
            bool curCut = false;   // cur 앞부분을 버렸다
            auto flush = [&](bool partial) {
                if (partial && cur.empty() && !curCut) return;
                std::string l = curCut ? "… " + cur : cur;
                tail.push_back(l);
                tailBytes += l.size();
                while (tail.size() > kTailLines || (tailBytes > kTailBytes && tail.size() > 1)) {
                    tailBytes -= tail.front().size();
                    tail.pop_front();
                }
                ++logLines;
                cur.clear();
                curCut = false;
            };
            std::vector<char> b(1 << 16);
            while (logF.read(b.data(), (std::streamsize)b.size()) || logF.gcount() > 0) {
                const std::streamsize n = logF.gcount();
                logSize += (unsigned long long)n;
                for (std::streamsize i = 0; i < n; ++i) {
                    if (b[(size_t)i] == '\n') { flush(false); continue; }
                    cur += b[(size_t)i];
                    if (cur.size() > 2 * kTailBytes) { cur.erase(0, cur.size() - kTailBytes); curCut = true; }
                }
                if (!logF) break;
            }
            flush(true);
            if (!tail.empty() && tail.back().size() > kTailBytes) {   // 한 줄이 상한보다 길다 — 끝만
                tailBytes -= tail.back().size();
                tail.back() = "… " + tail.back().substr(tail.back().size() - kTailBytes);
                tailBytes += tail.back().size();
            }
        }
        if (logLines > tail.size() || tailBytes < logSize)
            console.println("  … 앞 " + std::to_string(logLines - tail.size()) + " 줄 생략(로그 " + std::to_string(logSize) +
                            " 바이트 가운데 끝 " + std::to_string(tailBytes) + " 바이트 남짓만 찍는다) — 전체: " + logAt);
        for (const auto& l : tail) console.println("  " + l);
        if (logLines==0) console.println("  (log empty — bat/redirect may have failed)");
        printKept(kept);
        if (gstop != GmshStop::None)
            console.println("  · 상한은 gmsh_timeout_s(기본 900 초) · gmsh_log_max_mb(기본 64 MB)로 바꾼다 — 퇴화한 면 · 아주 작은 lc_min 이면 "
                            "gmsh 가 오래 돌며 로그를 쏟는다");
        return 1;
    }
    console.success("Gmsh done");

    // 8. Parse MSH2
    std::vector<MshNode> gmshNodes;
    std::vector<MshElem> gmshElems;
    if (!parseMsh2(mshPath, gmshNodes, gmshElems, err)) {
        // Keep temp files so user can inspect the STL/geo/msh — 보이는 이름으로 남기고 말도 그 이름을 댄다
        const auto kept = keepForInspection(err);
        console.error(err);
        printKept(kept);
        return 1;
    }
    console.keyValue("Gmsh nodes",    std::to_string(gmshNodes.size()));
    console.keyValue("Gmsh TET4",     std::to_string(gmshElems.size()));

    // 9. Quality of Gmsh output
    if (cfg.qualityCheck) {
        console.header("Output Quality");
        reportQuality(gmshNodes, gmshElems, cfg.warnMinJac, console);
    }

    // 9b. Polish: iteratively re-mesh bad-element patches
    if (cfg.polish) {
        int badCount=0;
        {
            std::map<int,std::array<double,3>> nm;
            for (auto& n:gmshNodes) nm[n.id]={n.x,n.y,n.z};
            for (auto& e:gmshElems) if (mshJac(nm,e)<cfg.polishJac) ++badCount;
        }
        if (badCount>0) {
            console.header("Polishing bad patches");
            console.keyValue("Bad elements (J<"+[&](){std::ostringstream s;s<<cfg.polishJac;return s.str();}()+")", std::to_string(badCount));
            std::string polishLimit;
            bool improved = polishMesh(gmshNodes, gmshElems, gmshExe, ar, cfg,
                                       outDir.string(), stem, console, polishLimit);
            if (!polishLimit.empty()) {   // gmsh 상한(B9) — 덱을 쓰지 않고 멈춘다(이 실행의 임시 파일도 지운다)
                console.error("[meshfix] polish: " + polishLimit);
                for (auto& p : {stlPath, geoPath, mshPath, logPath}) { std::error_code ec; fs::remove(p, ec); }
                return 1;
            }
            if (improved && cfg.qualityCheck) {
                console.header("Post-Polish Quality");
                reportQuality(gmshNodes, gmshElems, cfg.warnMinJac, console);
            }
        }
    }

    // 10. Build final IDs
    std::vector<FinalNode> finalNodes;
    std::vector<FinalElem> finalElems;
    int nodesAdded=0, elemsAdded=0;
    std::string idWhy;
    buildFinalMesh(mesh, cfg.pid, cfg,
                   gmshNodes, gmshElems,
                   finalNodes, finalElems,
                   nodesAdded, elemsAdded, console, idWhy);
    if (!idWhy.empty()) {   // 정수 상한 — 쓰지 않는다(gmsh 가 쓴 임시 파일도 지운다 — 아래 쓰기 길과 같다)
        for (auto& p : {stlPath, geoPath, mshPath, logPath}) { std::error_code ec; fs::remove(p, ec); }
        console.error("[meshfix] " + idWhy + " — 출력 파일을 쓰지 않았습니다");
        return 1;
    }
    console.keyValue("Nodes added to model",    std::to_string(nodesAdded));
    console.keyValue("Elements added to model", std::to_string(elemsAdded));

    // 11. Collect IDs to remove from model — 다른 파트가 쓰는 절점은 남긴다(`preview` 와 같은 판정)
    std::set<int> removeElems;
    for (auto& [eid,e] : mesh.elements)
        if (e.partId==cfg.pid&&isTet4(e)) removeElems.insert(eid);
    std::set<int> removeNodes = removalCandidates(mesh, cfg.pid);
    // In fixed mode, keep original boundary nodes (they stay in model untouched)
    if (cfg.boundaryNodes=="fixed") {
        auto bndMap = matchBoundaryNodes(mesh, cfg.pid, gmshNodes, cfg.snapTolerance);
        for (auto& [gid,oid] : bndMap) removeNodes.erase(oid);
    }

    // 11b. ★지울 절점을 가리키는 칸 — **같은 자리의 새 절점으로 바꿔 쓴다**(재결속 · plan2 P2-6). 못 풀면 쓰지 않는다.
    //      예전에는 다시 짠 파트의 옛 절점을 `*SET_NODE_LIST`·`*BOUNDARY_SPC_NODE`·`*DATABASE_HISTORY_NODE` 가 그대로
    //      가리킨 덱을 rc 0 으로 냈다(실측 2026-10-16) — LS-DYNA 는 세트가 없는 절점을 가리키면 키워드 단계에서 멈춘다
    //      (현장 실측 Error 10233). 짝은 그 파트의 **새 절점** 가운데 옛 자리에서 `snap_tolerance` 안의 가장 가까운 것이다
    //      (`fixed` 의 경계 짝 찾기와 같은 공차). 이웃 파트의 절점으로는 옮기지 않는다 — 다른 물체로 옮겨 가면 안 된다.
    //      인클루드 안 · 자유형식 줄 · 짝 없음(내부 절점은 거의 언제나 그렇다)은 못 푼 것이다.
    std::map<size_t, std::vector<std::array<int,3>>> fieldEdits;   // 주 덱 0-기반 줄 → {열, 폭, 새 번호}
    size_t rebound = 0;
    std::set<int> reboundIds;   // 옮겨 쓴 칸이 가리키게 된 새 절점(A4 경고의 수에서 뺀다 — 그 절점은 옛 절점의 세트 · 줄을 받았다)
    {
        const auto hits = refsToNodes(cfg.model, removeNodes);
        if (!hits.empty()) {
            const double tol = std::max(cfg.snapTolerance, 0.0);
            const double cell = std::max(tol, 1e-9);
            auto keyOf = [cell](double x, double y, double z) {
                const long long ix = (long long)std::floor(x / cell), iy = (long long)std::floor(y / cell),
                                iz = (long long)std::floor(z / cell);
                return std::array<long long,3>{ix, iy, iz};
            };
            std::map<std::array<long long,3>, std::vector<size_t>> grid;
            for (size_t k = 0; k < finalNodes.size(); ++k)
                if (finalNodes[k].id > 0) grid[keyOf(finalNodes[k].x, finalNodes[k].y, finalNodes[k].z)].push_back(k);
            struct Unres { NodeRefHit h; std::string why; };
            std::vector<Unres> unresolved;
            for (const auto& h : hits) {
                if (!h.file.empty()) { unresolved.push_back({h, "인클루드 안이라 바꿔 쓸 수 없다"}); continue; }
                if (h.col < 0) { unresolved.push_back({h, "자유형식·칸이 어긋난 줄이라 제자리에 바꿔 쓸 수 없다"}); continue; }
                const Node* on = mesh.getNode(h.node);
                if (!on) { unresolved.push_back({h, "그 절점을 읽지 못했다"}); continue; }
                const auto k0 = keyOf(on->position.x, on->position.y, on->position.z);
                double best = tol * tol;
                int bestId = 0, ties = 0;
                for (long long dx = -1; dx <= 1; ++dx)
                    for (long long dy = -1; dy <= 1; ++dy)
                        for (long long dz = -1; dz <= 1; ++dz) {
                            auto it = grid.find({k0[0] + dx, k0[1] + dy, k0[2] + dz});
                            if (it == grid.end()) continue;
                            for (size_t k : it->second) {
                                const auto& fn = finalNodes[k];
                                const double ex = fn.x - on->position.x, ey = fn.y - on->position.y,
                                             ez = fn.z - on->position.z;
                                const double d2 = ex * ex + ey * ey + ez * ez;
                                if (d2 < best) { best = d2; bestId = fn.id; ties = 1; }
                                else if (d2 == best && bestId != 0 && fn.id != bestId) ++ties;
                            }
                        }
                if (bestId == 0) {
                    unresolved.push_back({h, "다시 짠 메시에 같은 자리(공차 " + std::to_string(tol) + ") 절점이 없다"});
                    continue;
                }
                if (ties > 1) { unresolved.push_back({h, "같은 거리의 새 절점이 여럿이다"}); continue; }
                if ((int)std::to_string(bestId).size() > h.width) {
                    unresolved.push_back({h, "새 번호 " + std::to_string(bestId) + " 가 칸 폭을 넘는다"});
                    continue;
                }
                fieldEdits[h.line - 1].push_back({h.col, h.width, bestId});
                ++rebound;
                reboundIds.insert(bestId);
            }
            if (!unresolved.empty()) {
                console.error("다시 짠 PID " + std::to_string(cfg.pid) + " 에서 지울 절점을 가리키는 칸 " +
                              std::to_string(hits.size()) + "곳 가운데 " + std::to_string(unresolved.size()) +
                              "곳을 같은 자리의 새 절점으로 옮기지 못했다 — 그대로 쓰면 LS-DYNA 가 키워드 단계에서 "
                              "멈춘다. 덱을 쓰지 않았다");
                size_t shown = 0;
                for (size_t k = 0; k < unresolved.size(); ++k) {
                    const auto& u = unresolved[k];
                    if (k > 0 && u.h.line == unresolved[k - 1].h.line && u.h.file == unresolved[k - 1].h.file) continue;
                    if (shown++ >= 20) { console.println("  …"); break; }
                    console.println("  line " + std::to_string(u.h.line) + " " + u.h.kw + ": 절점 " +
                                    std::to_string(u.h.node) + " — " + u.why +
                                    (u.h.file.empty() ? "" : " — 인클루드 " + u.h.file));
                }
                console.println("  · 표면 절점이면 `boundary_nodes: fixed` 가 원래 번호를 지킨다");
                console.println("  · 내부 절점이면 그 카드를 남는 절점이나 세트로 옮긴 뒤 다시 돌린다");
                console.println("  · gmsh 를 돌리기 전에 보려면 `preview: true`");
                for (auto& p : {stlPath, geoPath, mshPath, logPath}) { std::error_code ec; fs::remove(p, ec); }
                return 1;
            }
            console.println("  재결속 — 지울 절점을 가리키던 칸 " + std::to_string(rebound) +
                            "곳을 같은 자리(공차 " + std::to_string(tol) + ")의 새 절점으로 바꿨다");
        }
    }

    // ★새 형상 경고(사용자 결정 A4 · 12-19) — 다시 짠 파트의 절점이 목록 세트 · IV · SPC 줄에 있었으면 새 절점 수를 한 줄로(새 절점은 넣지 않는다)
    std::string a4Warn;
    {
        std::vector<int> src;
        for (const auto& [eid, e] : mesh.elements) if (e.partId == cfg.pid) mesh.forEachElementNode(e, [&](int n) { src.push_back(n); });
        size_t made = 0;
        for (const auto& fn : finalNodes) if (!mesh.getNode(fn.id) && !reboundIds.count(fn.id)) ++made;
        a4Warn = KooRemapper::newnoderefs::newGeometryWarning("meshfix", made, KooRemapper::newnoderefs::sourceRefsFile(cfg.model, src));
    }

    // 12. Splice
    console.info("Writing output: " + cfg.output);
    if (!spliceMesh(cfg.model, cfg.output, cfg.pid,
                    removeNodes, removeElems, finalNodes, finalElems, fieldEdits, err,
                    mfHasInherit ? &mfInherit : nullptr, mfInheritKw)) {
        console.error(err);
        for (auto& p : {stlPath,geoPath,mshPath,logPath}) { std::error_code ec; fs::remove(p,ec); }
        return 1;
    }
    // 쓰기 뒤 재검사 — 쓴 덱이 지운 절점을 아직 가리키면 이 op 의 결함이다(같은 정본 함수로 본다)
    if (!refsToNodes(cfg.output, removeNodes).empty()) {
        console.error("쓴 덱이 지운 절점을 아직 가리킨다 — 이 op 의 결함이다. 산출을 지웠다: " + cfg.output);
        std::error_code ec; fs::remove(cfg.output, ec);
        for (auto& p : {stlPath,geoPath,mshPath,logPath}) { std::error_code ec2; fs::remove(p,ec2); }
        return 1;
    }
    console.success("Output written");
    if (const std::string w = KooRemapper::foamref::check("meshfix", cfg.model, cfg.output); !w.empty()) console.warning(w);
    if (!a4Warn.empty()) console.println(a4Warn);

    // 13. Cleanup temp files
    for (auto& p : {stlPath, geoPath, mshPath, logPath}) {
        std::error_code ec; fs::remove(p, ec);
    }

    timer.stop();
    console.info("Total time: " + timer.elapsedString());
    return 0;
}
