#include "parser/DeckNewline.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IncludeScan.h"   // scanFile — 흘려 읽어 인클루드가 있나만 본다
#include "parser/IncludeClosure.h"   // FlatDeck — flatten_includes(2026-10-17)
#include "parser/IdAllocator.h"   // 인클루드 닫힘 · 못 본 자리 경고
#include "parser/ElementCardLayout.h"   // scalarNodeMaxIdFile — 스칼라 절점 번호 위로 낸다
#include "parser/ElemRefScan.h"   // 지운 사면체를 가리키는 카드(2026-12-05 · H3)
#include "commands/tetremesh.h"
#include "assembly/ModelAssembler.h"   // missingPartsWhy — 없는 파트 번호(assemble 과 같은 규칙)
#include "core/Mesh.h"
#include "parser/KFileReader.h"
#include "parser/KFileWriter.h"
#include "parser/FoamReference.h"   // 기준 형상 카드가 산출의 메시와 맞나
#include "parser/NewNodeRefs.h"   // 새 형상 경고(사용자 결정 A4)
#include "remesh/PatchExtractor.h"
#include "remesh/RemeshOrchestrator.h"
#include "remesh/LocalImproveRemesher.h"
#include "remesh/TetCheck.h"   // 쓰기 전 관문(2026-12-05)
#include "remesh/TetGenRemesher.h"
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "util/Timer.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include <cstdint>
#include <fstream>
#include <memory>
#include <algorithm>
#include <sstream>
#include <string>
#include <utility>
#include <map>
#include <set>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]

namespace {

// Minimal flat YAML reader for the tetremesh config.
//   model: <input.k>
//   output: <output.k>
//   backend: localimprove | tetgen           (default: localimprove)
//   target_pids: [1, 2, 3]                   (optional; empty = all)
//   quality:
//     min_jacobian: 0.2
//     max_aspect_ratio: 8.0
//   patch:
//     ring_expand: 2
//     surface_flatness_deg: 5.0
//     surface_move_tolerance: 0.1
//     preserve_multi_material: true
//   improve:
//     laplacian_iters: 5
//     max_outer_iters: 3
//     allow_subdivide: true
//   tetgen:
//     quality_ratio: 1.4
//     min_dihedral_deg: 10.0

struct Cfg {
    std::vector<std::string> warnings;   // 읽다 본 모르는 키(D12 — 경고 한 줄씩 · rc 그대로)
    std::string model;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    std::string flattenBad;         // 참·거짓으로 못 읽은 값(실행할 때 말한다)
    std::string output;
    std::string backend = "localimprove";   // "localimprove" | "tetgen"
    std::string fallback = "";              // "" | "localimprove" | "tetgen"
    bool reportOnly = false;                // scan + report quality, no modify

    // ---- selection ----
    std::string selectionMode = "bad_quality";   // "bad_quality" | "explicit_ids"
    std::vector<int> selectedElementIds;         // EXPLICIT_IDS seed set
    std::string ringMode = "node";               // "node" | "face"
    std::vector<int> targetPids;

    double minJacobian   = 0.20;            // scaled Jac (1.0 = perfect tet)
    double maxAspectRatio = 8.0;

    int    ringExpand           = 2;
    double surfaceFlatnessDeg   = 5.0;
    double surfaceMoveTolerance = 0.0;
    bool   preserveMultiMaterial = true;

    int    laplacianIters = 5;
    int    maxOuterIters  = 3;
    bool   allowSubdivide = true;

    double tetgenQualityRatio = 1.4;
    double tetgenMinDihedral  = 10.0;

    // ---- iterative driver ----
    bool   iterate              = false;    // wrap orchestrator.run() in
                                            // a loop until target hit
    int    iterMax              = 10;
    double iterTarget           = 0.30;     // min scaledJac target
    double iterConvergenceTol   = 0.01;     // early-stop if no improvement
    bool   iterKeepBest         = true;
};

std::string trim(std::string s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    size_t b = s.find_last_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    return s.substr(a, b - a + 1);
}
// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
std::string stripQuotes(std::string s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}
// 정수 목록 칸(target_pids · element_ids) — 칸마다 정수 전체(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔
//   `iss >> x` 가 못 읽는 칸에서 말없이 멈춰 「[1, 2x, 3]」 이 [1, 2] 였다(rc 0)
//   빈 칸(`[1, , 2]`)도 rc 1 이다(2026-12-19 · 검토 결정 Q6 — 예전엔 건너뛰었다). 끝 쉼표 뒤는 칸이 아니고, 쉼표 없는 빈칸 가름(「1 2 3」)은 예전처럼 받는다
std::vector<int> parseIntList(const std::string& key, const std::string& v) {
    std::vector<int> out;
    std::string t = v;
    for (auto& c : t) if (c == '[' || c == ']') c = ' ';
    std::vector<std::string> cells;
    {
        std::string cur;
        for (char c : t) { if (c == ',') { cells.push_back(cur); cur.clear(); } else cur += c; }
        cells.push_back(cur);
    }
    for (size_t i = 0; i < cells.size(); ++i) {
        std::istringstream iss(cells[i]);
        std::string tok;
        bool any = false;
        while (iss >> tok) { out.push_back(KooRemapper::yamlInt(key, tok)); any = true; }
        const bool lastAfterComma = (i + 1 == cells.size() && i > 0);
        if (!any && cells.size() > 1 && !lastAfterComma) KooRemapper::yamlInt(key, "");   // 빈 칸 — 던진다
    }
    return out;
}

bool readConfig(const std::string& path, Cfg& cfg, std::string& err) {
    KooRemapper::YamlIn f(path);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { if (f.error().empty()) err = "Cannot open " + path; else err = f.error(); return false; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다
    std::string line;
    std::string section;  // "" / "quality" / "patch" / "improve" / "tetgen"
    int sectionIndent = -1;
    // D12(2026-12-03) — 구역마다 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard topG("tetremesh", {"model", "flatten_includes", "output", "backend", "fallback", "report_only",
        "target_pids", "selection_mode", "element_ids", "ring_mode", "iterate", "quality", "patch", "improve", "tetgen", "selection"});
    const std::map<std::string, std::vector<std::string>> secKeys = {
        {"selection", {"mode", "element_ids", "ring_mode", "ring_expand"}},
        {"iterate", {"max_iterations", "quality_target", "convergence_tol", "keep_best"}},
        {"quality", {"min_jacobian", "max_aspect_ratio"}},
        {"patch", {"ring_expand", "surface_flatness_deg", "surface_move_tolerance", "preserve_multi_material"}},
        {"improve", {"laplacian_iters", "max_outer_iters", "allow_subdivide"}},
        {"tetgen", {"quality_ratio", "min_dihedral_deg"}}};
    std::vector<std::string> warned;
    // ★블록 목록(값 없는 `target_pids:` · `element_ids:` 아래 `- N` 줄 — 2026-12-19 · 12차 RD). 예전엔 대시 줄이 쌍점이 없다고 버려져
    //   `target_pids:` 블록은 모든 파트를, `element_ids:` 블록은 고른 요소 0 개를 rc 0 으로 다뤘다(흐름 꼴 [2] 만 읽었다). 칸마다 정수 전체이고
    //   값도 항목도 없으면 빈 값(null)으로 rc 1 이다(수 칸 한 규칙 · 12-13 결정)
    std::vector<int>* blockList = nullptr;
    std::string blockKey;
    int blockIndent = 0, blockItems = 0;
    auto closeBlock = [&]() {
        if (blockList && blockItems == 0) KooRemapper::yamlInt(blockKey, "");   // 던진다(값도 항목도 없다)
        blockList = nullptr;
    };
    while (std::getline(f, line)) {
        // 예전엔 줄 전체를 첫 '#' 에서 잘라 따옴표 안 #('"tet # 1.k"')이나 붙은 #('tet#1.k')까지 날아갔다
        size_t first = line.find_first_not_of(" \t\r\n");
        if (first == std::string::npos || line[first] == '#') continue;

        // determine indent (count leading spaces)
        int indent = 0;
        while (indent < (int)line.size() && (line[indent] == ' ' || line[indent] == '\t'))
            ++indent;
        std::string body = trim(line);
        if (blockList && indent >= blockIndent && (body == "-" || body.rfind("- ", 0) == 0)) {
            blockList->push_back(KooRemapper::yamlInt(blockKey, trim(KooRemapper::yamlStripComment(body.substr(1)))));
            ++blockItems;
            continue;
        }
        closeBlock();
        size_t colon = body.find(':');
        if (colon == std::string::npos) continue;
        std::string key = trim(body.substr(0, colon));
        std::string val = stripQuotes(trim(KooRemapper::yamlStripComment(body.substr(colon + 1))));

        // Section start: top-level key with empty value -> opens section
        if (indent == 0) {
            section.clear();
            sectionIndent = -1;
            if (val.empty() &&
                (key == "quality" || key == "patch" || key == "improve" ||
                 key == "tetgen" || key == "selection" || key == "iterate")) {
                section = key;
                sectionIndent = 0;
                continue;
            }
        } else if (sectionIndent < 0 || indent <= sectionIndent) {
            section.clear();
        }

        // D12 — 모르는 키는 경고 한 줄
        if (section.empty()) {
            if (auto m = topG.check(key); !m.empty()) cfg.warnings.push_back(m);
        } else if (auto it = secKeys.find(section); it != secKeys.end() && !KooRemapper::yamlKnownKey(key, it->second)) {
            KooRemapper::yamlRefusePidKey("tetremesh", key, it->second, section + " 아래");   // 파트를 고르는 칸 — rc 1
            const std::string id = section + "." + key;
            if (!KooRemapper::yamlKnownKey(id, warned)) {
                warned.push_back(id);
                cfg.warnings.push_back(KooRemapper::yamlUnknownKeyMessage("tetremesh", key, it->second, section + " 아래"));
            }
        }

        // Top-level keys
        if (section.empty()) {
            if      (key == "model")        cfg.model = val;
            else if (key == "flatten_includes") { bool ok = true; cfg.flattenIncludes = KooRemapper::yamlBoolValue(val, ok); if (!ok) cfg.flattenBad = val; }
            else if (key == "output")       cfg.output = val;
            else if (key == "backend")      cfg.backend = val;
            else if (key == "fallback")     cfg.fallback = val;
            else if (key == "report_only")  cfg.reportOnly = KooRemapper::yamlBool(key, val, cfg.reportOnly);
            else if (key == "target_pids")  { cfg.targetPids = parseIntList("target_pids", val);
                                              if (val.empty()) { blockList = &cfg.targetPids; blockKey = key; blockIndent = indent; blockItems = 0; } }
            // Convenience: top-level selection_mode / element_ids /
            // ring_mode / iterate (without nesting under section)
            else if (key == "selection_mode") cfg.selectionMode = val;
            else if (key == "element_ids")    { cfg.selectedElementIds = parseIntList("element_ids", val);
                                                if (val.empty()) { blockList = &cfg.selectedElementIds; blockKey = key; blockIndent = indent; blockItems = 0; } }
            else if (key == "ring_mode")      cfg.ringMode = val;
            else if (key == "iterate")      { /* may also be section header */
                // bool form: iterate: true
                if (!val.empty()) cfg.iterate = KooRemapper::yamlBool(key, val, cfg.iterate);
            }
            continue;
        }

        // Section keys — 수 칸은 값 전체가 수일 때만(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1 · 예전엔 std::stoi ·
        //   std::stod 가 앞머리 수만 읽었고 수가 아니면 「stoi」 오류였다)
        if (section == "selection") {
            if      (key == "mode")              cfg.selectionMode = val;
            else if (key == "element_ids")       { cfg.selectedElementIds = parseIntList("element_ids", val);
                                                   if (val.empty()) { blockList = &cfg.selectedElementIds; blockKey = key; blockIndent = indent; blockItems = 0; } }
            else if (key == "ring_mode")         cfg.ringMode = val;
            else if (key == "ring_expand")       cfg.ringExpand = KooRemapper::yamlInt("ring_expand", val);
        } else if (section == "iterate") {
            cfg.iterate = true;  // any sub-key under section enables it
            if      (key == "max_iterations")   cfg.iterMax = KooRemapper::yamlInt("max_iterations", val);
            else if (key == "quality_target")   cfg.iterTarget = KooRemapper::yamlReal("quality_target", val);
            else if (key == "convergence_tol")  cfg.iterConvergenceTol = KooRemapper::yamlReal("convergence_tol", val);
            else if (key == "keep_best")        cfg.iterKeepBest = KooRemapper::yamlBool(key, val, cfg.iterKeepBest);
        } else if (section == "quality") {
            if      (key == "min_jacobian")     cfg.minJacobian = KooRemapper::yamlReal("min_jacobian", val);
            else if (key == "max_aspect_ratio") cfg.maxAspectRatio = KooRemapper::yamlReal("max_aspect_ratio", val);
        } else if (section == "patch") {
            if      (key == "ring_expand")            cfg.ringExpand = KooRemapper::yamlInt("ring_expand", val);
            else if (key == "surface_flatness_deg")   cfg.surfaceFlatnessDeg = KooRemapper::yamlReal("surface_flatness_deg", val);
            else if (key == "surface_move_tolerance") cfg.surfaceMoveTolerance = KooRemapper::yamlReal("surface_move_tolerance", val);
            else if (key == "preserve_multi_material") cfg.preserveMultiMaterial = KooRemapper::yamlBool(key, val, cfg.preserveMultiMaterial);
        } else if (section == "improve") {
            if      (key == "laplacian_iters")  cfg.laplacianIters = KooRemapper::yamlInt("laplacian_iters", val);
            else if (key == "max_outer_iters")  cfg.maxOuterIters = KooRemapper::yamlInt("max_outer_iters", val);
            else if (key == "allow_subdivide")  cfg.allowSubdivide = KooRemapper::yamlBool(key, val, cfg.allowSubdivide);
        } else if (section == "tetgen") {
            if      (key == "quality_ratio")    cfg.tetgenQualityRatio = KooRemapper::yamlReal("quality_ratio", val);
            else if (key == "min_dihedral_deg") cfg.tetgenMinDihedral  = KooRemapper::yamlReal("min_dihedral_deg", val);
        }
    }
    closeBlock();   // 파일 끝의 블록(값도 항목도 없으면 rc 1)
    if (cfg.model.empty() || cfg.output.empty()) {
        err = "Required keys missing: model, output";
        return false;
    }
    return true;
}

// 셸 · 두께 셸 요소의 지문(수 + 번호 · 파트 · 절점을 번호 차례로 섞은 값). 쓰기가 그 블록을 읽은 덱에서 줄째 옮기므로
// (`KFileWriter::setVerbatimShellSource`) 리메시가 그 요소를 건드리지 않았음을 쓰기 전에 본다 — 달라졌으면 옮길 줄이 낡은 것이다
std::pair<size_t, std::uint64_t> shellFingerprint(const KooRemapper::Mesh& mesh) {
    size_t n = 0;
    std::uint64_t h = 1469598103934665603ull;
    auto mix = [&h](int v) { h = (h ^ static_cast<std::uint32_t>(v)) * 1099511628211ull; };
    for (const auto& [id, e] : mesh.elements) {
        if (e.type != KooRemapper::ElementType::QUAD4 && !mesh.thickShellIds.count(id)) continue;
        ++n;
        mix(e.id);
        mix(e.partId);
        for (int nd : e.nodeIds) mix(nd);
    }
    return {n, h};
}

}  // anonymous namespace

int runTetRemesh(const std::string& configPath,
                 const KooRemapper::ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(configPath, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("tetremesh", tabLine));
            return 1;
        }
    }
    using namespace KooRemapper;
    using namespace KooRemapper::remesh;

    Cfg cfg;
    std::string err;
    if (!readConfig(configPath, cfg, err)) {
        for (const auto& w : cfg.warnings) console.warning(w);   // 멈추기 전에 모은 모르는 키 경고부터(D12 · 2026-12-04)
        console.error("tetremesh config: " + err);
        return 1;
    }
    for (const auto& w : cfg.warnings) console.warning(w);   // D12 — 모르는 키(rc 그대로)

    // YAML 안의 상대 경로 = 그 YAML 폴더 기준 (§3.1(a), 다른 op 과 같은 규칙).
    // 예전엔 tetremesh 만 작업 폴더 기준이라 'tetremesh cfg/tr.yaml' 의 '../data/box.k' 를 열지 못했다.
    {
        std::string configDir;
        size_t lastSlash = configPath.find_last_of("/\\");
        if (lastSlash != std::string::npos) configDir = configPath.substr(0, lastSlash);
        cfg.model  = KooRemapper::yamlResolvePath(configDir, cfg.model);
        cfg.output = KooRemapper::yamlResolvePath(configDir, cfg.output);
    }
    // ★쓰기 관문(2026-11-07 · output_guard) — 산출이 설정 · 모델 · 그 인클루드와 같은 파일이면 읽기 · 쓰기 전에 거절한다.
    //   이 op 은 *NODE · *ELEMENT 만 다시 쓰므로 output == model 이면 재질 · 접촉 · *INCLUDE 가 다 사라졌다
    if (!cfg.reportOnly &&
        KooRemapper::output_guard::refuse("tetremesh", {cfg.output}, KooRemapper::output_guard::configAndModel(configPath, cfg.model), console))
        return 1;

    Timer timer;

    // ★인클루드(2026-10-17) — 이 op 은 리더가 본 메시만 다시 쓴다(`KFileWriter::writeFile`). 메시가 인클루드 안에 있으면
    //   **빈 덱**이 rc 0 으로 나갔다(실측 — 절점·요소·*INCLUDE 가 다 없다). 펼치거나 멈춘다.
    const std::string modelOrig = cfg.model;
    if (!cfg.flattenBad.empty())
        console.warning("flatten_includes 값 「" + cfg.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    KooRemapper::include_closure::FlatDeck flat;
    if (cfg.flattenIncludes) {
        std::string why;
        if (!flat.make(cfg.model, why)) { console.error("flatten_includes: " + why); return 1; }
        if (flat.active()) {
            console.info("flatten_includes: 인클루드 " + std::to_string(flat.files()) + "개를 펼쳐 한 덱으로 고친다 — 산출은 홀로 선다");
            cfg.model = flat.path();
        }
    }
    const bool splitDeck = !flat.active() && KooRemapper::include_scan::scanFile(cfg.model).count > 0;

    console.info("Loading mesh: " + cfg.model);
    KooRemapper::include_closure::FlatDeck solved;   // 번호를 `&변수` · `<식>` 으로 적은 절점 · 요소도 읽는다(2026-12-28 — 예전엔 그 줄을 잃은 덱을 rc 0 으로 냈다)
    {
        std::string why;
        if (!solved.makeSolvedMesh(cfg.model, why)) { console.error(why + " — 출력 파일을 쓰지 않았습니다"); return 1; }
        if (solved.active()) cfg.model = solved.path();
    }
    // 인클루드 닫힘을 읽어 그 안의 노드·요소 번호까지 센다(2026-10-16) — 주 덱과 같은 리더로, 못 본 자리만 말한다.
    KooRemapper::include_closure::ReaderMax inclMax;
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
        inclMax = KooRemapper::include_closure::readerMax(mainLines, incl);
        KooRemapper::ids::warnUnsure(console, inclMax.unsure);
    }
    KFileReader reader;
    Mesh mesh;
    try {
        mesh = reader.readFile(cfg.model);
    } catch (const std::exception& e) {
        console.error(std::string("Failed to load mesh: ") + e.what());
        return 1;
    }
    console.success("Loaded " + std::to_string(mesh.getNodeCount()) + " nodes, " +
                   std::to_string(mesh.getElementCount()) + " elements");
    // ★없는 파트 번호면 멈춘다(2026-12-22 · 사용자 결정 「모두 멈춘다」 — 예전엔 고칠 요소 0 개로 rc 0 이거나 섞인 번호를 말없이 건너뛰었다)
    if (const std::string why = ModelAssembler::missingPartsWhy("tetremesh", cfg.targetPids, cfg.model, &mesh); !why.empty()) {
        console.error(why);
        return 1;
    }
    const auto shellsRead = shellFingerprint(mesh);
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(mesh); !w.empty()) console.warning(w);
    // 쓰기 전 관문(아래)이 견줄 입력 값 — 메시를 바꾸기 전에 잰다(report_only 는 쓰지 않으니 재지 않는다)
    const TetMeshStats statsRead = cfg.reportOnly ? TetMeshStats{} : tetMeshStats(mesh);
    // 읽은 사면체 번호 — 쓰기 전에 사라진 번호(정말 바뀐 사면체 — 안 바뀐 것은 번호 그대로다)를 가리키는 카드를 알린다(H3)
    std::set<int> tetsRead;
    if (!cfg.reportOnly)
        for (const auto& [eid, e] : mesh.elements)
            if (e.type == ElementType::TET4) tetsRead.insert(eid);
    if (splitDeck && !cfg.reportOnly) {
        // 이 op 은 리더가 본 메시만 다시 쓴다 — 메시가 인클루드 안에만 있으면 **빈 덱**이 나간다(실측 rc 0). 주 덱에 메시가
        // 있으면 그것을 고치되 인클루드 안의 메시·카드는 산출에 없다고 말한다.
        if (mesh.getElementCount() == 0) {
            console.error("주 덱에 요소가 하나도 없다 — 메시는 *INCLUDE 안에 있다. tetremesh 는 주 덱에서 읽은 메시만 다시 쓰므로 "
                          "빈 덱이 나간다. `flatten_includes: true` 를 주면 닫힘을 펼쳐 한 덱으로 고친다");
            return 1;
        }
        console.warning("이 덱은 *INCLUDE 로 쪼개져 있다 — 산출은 주 덱의 메시만 담는다(인클루드 안의 메시·카드는 없다). "
                        "같이 고치려면 `flatten_includes: true`");
    }
    // ★주 덱 요소의 절점이 인클루드에 있으면 멈춘다(2026-12-19 · 12차 RD C2 (가) 「tetremesh 는 절점이 인클루드에 있으면 shellmap(Q3)과 같은 글로
    //   rc 1」) — 이 op 은 주 덱의 *NODE · *ELEMENT 만 다시 쓴다. 예전엔 그 절점을 못 읽고 산출에도 싣지 않아 없는 절점을 가리키는 요소가 든 덱을
    //   rc 0 으로 냈다. 주 덱과 인클루드에 겹친 번호도 같은 관문이다(Q4 — B4 글).
    //   글 꼬리는 제 키를 먼저(2026-12-20 사용자 결정 「제 키를 먼저 + strip — … 이 op 의 flatten_includes: true 로 펼치거나 strip 의 flatten_includes:
    //   true 로 펼친 한 파일을 주십시오」) · 이 op 은 절점을 옮기지 않으니 「그 절점을 싣지 못한다」(위 [WARN] 줄과 한 길)
    if (splitDeck) {
        std::set<int> missing, present;
        for (const auto& [eid, e] : mesh.getElements()) {
            (void)eid;
            mesh.forEachElementNode(e, [&](int nid) { if (nid > 0) (mesh.getNode(nid) ? present : missing).insert(nid); });
        }
        const std::string why = KooRemapper::include_closure::mainOnlyNodesRefusal(
            "tetremesh", cfg.model, present, missing,
            "이 op 의 flatten_includes: true 로 펼치거나 strip 의 flatten_includes: true 로 펼친 한 파일을 주십시오", nullptr,
            "주 덱의 *NODE · *ELEMENT 만 다시 쓰므로 그 절점을 싣지 못한다");
        if (!why.empty()) { console.error(why); return 1; }
    }

    PatchExtractor::Config pc;
    pc.targetPids            = cfg.targetPids;
    pc.minJacobianThreshold  = cfg.minJacobian;
    pc.maxAspectRatio        = cfg.maxAspectRatio;
    pc.ringExpand            = cfg.ringExpand;
    pc.surfaceFlatnessDeg    = cfg.surfaceFlatnessDeg;
    pc.surfaceMoveTolerance  = cfg.surfaceMoveTolerance;
    pc.preserveMultiMaterial = cfg.preserveMultiMaterial;
    pc.laplacianIters        = cfg.laplacianIters;
    pc.maxOuterIters         = cfg.maxOuterIters;
    pc.allowSubdivide        = cfg.allowSubdivide;
    pc.tetgenQualityRatio    = cfg.tetgenQualityRatio;
    pc.tetgenMinDihedral     = cfg.tetgenMinDihedral;

    // selection mode
    {
        std::string sm = cfg.selectionMode;
        for (auto& c : sm) c = (char)std::tolower((unsigned char)c);
        if (sm == "explicit_ids" || sm == "explicit") {
            pc.selectionMode = PatchExtractor::SelectionMode::EXPLICIT_IDS;
            pc.selectedElementIds = cfg.selectedElementIds;
            if (cfg.selectedElementIds.empty()) {
                console.warning("selection_mode=explicit_ids but element_ids list is empty");
            }
        } else {
            pc.selectionMode = PatchExtractor::SelectionMode::BAD_QUALITY;
        }
    }
    {
        std::string rm = cfg.ringMode;
        for (auto& c : rm) c = (char)std::tolower((unsigned char)c);
        pc.ringMode = (rm == "face")
            ? PatchExtractor::RingMode::FACE
            : PatchExtractor::RingMode::NODE;
    }

    auto makeBackend = [](std::string key) -> std::shared_ptr<Remesher> {
        for (auto& c : key) c = (char)std::tolower((unsigned char)c);
        if (key == "tetgen")     return std::make_shared<TetGenRemesher>();
        if (key == "localimprove" || key.empty())
                                  return std::make_shared<LocalImproveRemesher>();
        return nullptr;
    };

    // ★TetGen 을 넣지 않은 빌드(KOOREMAPPER_BUILD_TETGEN=OFF)에서 backend: tetgen 이면 경고 한 줄 뒤 localimprove 로 돈다(2026-12-04 ·
    //   사용자 결정 「localimprove 로 경고 뒤 전환」). 예전엔 모든 패치가 「TetGenRemesher not built」 로 실패하고 rc 0 · 산출은 입력 그대로였다
    {
        std::string key = cfg.backend;
        for (auto& c : key) c = (char)std::tolower((unsigned char)c);
        if (key == "tetgen" && !TetGenRemesher::available()) {
            console.warning("이 빌드에는 TetGen 이 없다 — localimprove 로 돈다(backend: tetgen · 빌드 플래그 KOOREMAPPER_BUILD_TETGEN 이 꺼진 빌드)");
            cfg.backend = "localimprove";
        }
    }
    auto backend  = makeBackend(cfg.backend);
    auto fallback = cfg.fallback.empty() ? nullptr : makeBackend(cfg.fallback);
    if (!backend) {
        console.error("Unknown backend: " + cfg.backend);
        return 1;
    }
    console.info("Backend: " + std::string(backend->name()) +
                 (fallback ? std::string("  fallback=") + fallback->name() : ""));

    // ★새 형상 경고(사용자 결정 A4 · 12-19) — tetgen 이 지은 새 절점(산출은 메시만 — 원본 카드를 옮겨 붙일 때)의 원천은 대상 파트의 절점이다
    std::vector<int> a4Src;
    if (cfg.backend == "tetgen") {
        const std::set<int> tp(cfg.targetPids.begin(), cfg.targetPids.end());
        for (const auto& [eid, e] : mesh.getElements())
            if (tp.empty() || tp.count(e.partId)) mesh.forEachElementNode(e, [&](int n) { a4Src.push_back(n); });
    }
    RemeshOrchestrator orch(pc, backend, fallback);
    // 인클루드에 이미 있는 번호 위로 낸다 · 스칼라 절점(`*NODE_SCALAR` — 리더가 담지 않는다)의 번호 위로도(셋째 묶음)
    orch.setIdFloor(std::max(inclMax.node, KooRemapper::scalarNodeMaxIdFile(cfg.model)), inclMax.elem);
    RemeshSummary summary;
    int skinBadPatches = 0;               // 쓰기 전 관문 ③ — 산출에 든 패치 가운데 끼운 뒤 겉면이 달라진 것
    long long skinAdded = 0, skinMissing = 0;
    if (cfg.reportOnly) {
        console.info("Report-only mode: scanning quality, no mesh changes will be written.");
        summary = orch.report(mesh);
    } else if (cfg.iterate) {
        // Iterative driver: keep remeshing until quality target met or
        // max iterations exhausted. Emits per-iteration summary inline.
        RemeshOrchestrator::IterativeOptions iopts;
        iopts.maxIterations  = cfg.iterMax;
        iopts.qualityTarget  = cfg.iterTarget;
        iopts.convergenceTol = cfg.iterConvergenceTol;
        iopts.keepBest       = cfg.iterKeepBest;
        iopts.verbose        = true;
        console.info("Iterative remesh: max=" + std::to_string(iopts.maxIterations) +
                     "  target=" + std::to_string(iopts.qualityTarget) +
                     "  keepBest=" + (iopts.keepBest ? "yes" : "no"));
        auto ires = orch.runIterative(mesh, iopts);
        // Use the best-iteration summary as the "primary" reported summary.
        if (ires.bestIteration >= 0 &&
            ires.bestIteration < (int)ires.perIteration.size()) {
            summary = ires.perIteration[ires.bestIteration];
        } else if (!ires.perIteration.empty()) {
            summary = ires.perIteration.back();
        }
        // 관문 ③ 은 산출에 든 반복까지 — 가장 나은 판으로 되돌렸으면 그 반복까지, 아니면 모든 반복
        {
            const int last = (iopts.keepBest && ires.bestIteration >= 0) ? ires.bestIteration : (int)ires.perIteration.size() - 1;
            for (int i = 0; i <= last && i < (int)ires.perIteration.size(); ++i) {
                skinBadPatches += ires.perIteration[i].skinBadPatches;
                skinAdded += ires.perIteration[i].skinAdded;
                skinMissing += ires.perIteration[i].skinMissing;
            }
        }
        std::cout << "\n";
        console.header("Iterative Driver Result");
        console.keyValue("Iterations run",     std::to_string(ires.iterationsRun));
        console.keyValue("Best iteration",     std::to_string(ires.bestIteration + 1));
        {
            std::ostringstream m; m << ires.bestMinJac;
            console.keyValue("Best min Jacobian", m.str());
        }
        console.keyValue("Target reached",     ires.targetReached ? "yes" : "no");
        // Print every iteration's brief stats
        for (size_t i = 0; i < ires.perIteration.size(); ++i) {
            const auto& s = ires.perIteration[i];
            std::ostringstream m;
            m << "iter " << (i + 1) << ": patches=" << s.patchCount
              << "  succeed=" << s.patchSucceeded
              << "  minJac " << s.minJacBefore << " -> " << s.minJacAfter;
            console.println("  " + m.str());
        }
    } else {
        summary = orch.run(mesh);
        skinBadPatches = summary.skinBadPatches;
        skinAdded = summary.skinAdded;
        skinMissing = summary.skinMissing;
    }
    // 새 번호가 정수 상한을 넘게 되는 덱은 쓰지 않는다(발급이 그 패치에서 멈췄다 — 메시는 반만 바뀌었을 수 있다)
    if (!orch.idError().empty()) {
        console.error(orch.idError());
        return 1;
    }

    std::cout << "\n";
    console.header("TET Remesh Summary");
    console.keyValue("Patches found",     std::to_string(summary.patchCount));
    console.keyValue("Patches succeeded", std::to_string(summary.patchSucceeded));
    if (summary.patchFailed > 0) {
        console.warning("Patches failed: " + std::to_string(summary.patchFailed));
    }
    // 굽은 겉면에서 겉면 절점이 옮겨 부피가 달라진 패치를 겉면 절점을 묶고 다시 돌렸다(2026-12-05 · 사용자 결정 F4 (나))
    if (summary.patchRerunPinned > 0)
        console.keyValue("Patches re-run pinned", std::to_string(summary.patchRerunPinned));
    console.keyValue("Elements removed",  std::to_string(summary.elementsRemoved));
    console.keyValue("Elements added",    std::to_string(summary.elementsAdded));
    // 패치에 들었지만 산출에 그대로 남아 원래 번호를 지킨 사면체(2026-12-05 — 예전엔 그것도 지우고 새 번호로 끼워 removed · added 에 셌다)
    console.keyValue("Elements unchanged", std::to_string(summary.elementsKept));
    console.keyValue("Nodes added",       std::to_string(summary.nodesAdded));
    {
        std::ostringstream b, a;
        b << summary.minJacBefore;
        a << summary.minJacAfter;
        console.keyValue("Min jacobian (before)", b.str());
        console.keyValue("Min jacobian (after)",  a.str());
    }
    for (const auto& m : summary.messages) {
        console.println("  " + m);
    }

    if (cfg.reportOnly) {
        console.info("Report-only: skipping output write.");
    } else {
        console.info("Writing: " + cfg.output);
        // 셸 · 두께 셸 블록은 읽은 덱에서 줄째 옮긴다 — 메시는 셸을 4절점 · 파트 번호로만 담아 8절점 셸 · 두께 카드 · 옵션 변형을
        // 되쓸 수 없다(2026-11-21 — 그것들을 rc 0 으로 잃었다). 리메시는 사면체만 바꾼다 — 셸이 달라졌으면 옮길 줄이 낡았으니 쓰지 않는다
        if (shellFingerprint(mesh) != shellsRead) {
            console.error("리메시 뒤의 셸 · 두께 셸 요소가 읽은 것과 다르다 — 그 블록은 읽은 덱에서 그대로 옮기므로 산출을 쓰지 않는다");
            return 1;
        }
        // ★옵션 변형 솔리드(`*ELEMENT_SOLID_ORTHO` · `_DOF` · `_TET4TOTET10` …)가 든 패치 — 부모가 모두 같은 키워드 · 덧카드면 새 사면체가
        //   그대로 물려받는다(RemeshOrchestrator · 2026-12-04 δ6a 설계 「권고대로」). 섞였으면(맨 요소와 변형 · 다른 덧카드) 물려줄 부모가 하나로
        //   정해지지 않아 그 부모의 표지가 지워진 요소에 남는다 — 쓰지 않는다(D17 · 그 전엔 변형이 든 패치는 늘 rc 1)
        {
            std::vector<int> gone;
            for (const auto& [eid, v] : mesh.elementVariants)
                if (!mesh.elements.count(eid)) gone.push_back(eid);
            if (!gone.empty()) {
                std::sort(gone.begin(), gone.end());
                std::string ids;
                for (size_t i = 0; i < gone.size() && i < 5; ++i) ids += (i ? ", " : "") + std::to_string(gone[i]);
                console.error("리메시가 옵션 변형 요소 " + std::to_string(gone.size()) + "개(EID " + ids + (gone.size() > 5 ? " …" : "") +
                              ")를 새 사면체로 바꿨는데 그 패치의 부모 요소가 키워드 · 덧카드가 섞여(맨 요소와 변형 · 덧카드가 다른 변형) "
                              "물려줄 부모가 하나로 정해지지 않는다 — 산출을 쓰지 않는다. 부모가 모두 같은 키워드 · 덧카드인 패치만 물려받는다 — "
                              "target_pids · element_ids 로 그 파트를 빼거나 나눠 돌린다(D17)");
                return 1;
            }
        }
        // ★쓰기 전 관문(2026-12-05 · δ8b · 사용자 결정 「둔다」) — ① 부호 부피 합이 입력과 같다(상대 1e-7 · 기준 입력의 Σ|V|) ② 한 면을
        //   셋 이상의 사면체가 쓰지 않는다 ③ 패치마다 끼운 뒤 겉면이 패치 겉면 그대로다. 어긋나면 쓰지 않는다(rc 1). 패치마다 검증
        //   (RemeshOrchestrator)이 백엔드 산출을 끼우기 전에 막지만, 이 관문은 끼운 뒤의 메시를 처음 값과 따로 다시 잰다(패치 사이 ·
        //   번호 맞추기 · 입력부터 어긋난 덱까지). 사면체 = 절점 넷이 서로 다른 TET4(tests 의 stats 와 같다)
        {
            const TetMeshStats statsNow = tetMeshStats(mesh);
            const WriteGate gate = checkBeforeWrite(statsRead, statsNow, skinBadPatches, skinAdded, skinMissing);
            if (!gate.ok) {
                console.error("쓰기 전 관문 — 리메시 산출이 입력과 어긋나 쓰지 않는다(backend " + std::string(backend->name()) +
                              (fallback ? std::string(" · fallback ") + fallback->name() : std::string()) + "): " + gate.describe());
                return 1;
            }
            console.info("쓰기 전 관문 통과 — " + gate.describe());
        }
        // ★지운 사면체를 가리키는 카드(2026-12-05 · δ8b · 사용자 결정 H3 (가)) — 산출은 메시만이라 그 카드는 산출에 없다. 쓰는 법대로 원본 덱의
        //   카드(세트 · 이력 · 초기 응력)를 옮겨 붙이면 없는 요소를 가리킨다 — 목록(키워드 · 줄 · 가리킨 수 · 앞의 번호 몇)을 [WARN] 으로 말하고
        //   산출은 쓴다(rc 0). 정본 idrefs 가 칸 뜻을 단정하지 못한 솔리드 블록은 수만 말한다. 예전엔 아무 말도 없었다
        {
            std::set<int> gone;
            for (int eid : tetsRead)
                if (!mesh.elements.count(eid)) gone.insert(eid);
            const auto refs = KooRemapper::elemrefs::scanDeck(cfg.model, gone, KooRemapper::idrefs::ElemFamily::Solid);
            if (refs.any()) {
                std::string ids;
                size_t k = 0;
                for (int e : gone) { if (k++ >= 5) { ids += " …"; break; } ids += (k > 1 ? ", " : "") + std::to_string(e); }
                console.warning("지운 사면체를 가리키는 카드가 덱에 있다 — 산출은 메시만이라 원본 덱의 카드를 옮겨 붙이면 없는 요소를 가리킨다(지운 사면체 " +
                                std::to_string(gone.size()) + " 개 · EID " + ids + (flat.active() ? " · 줄 번호는 펼친 덱의 줄" : "") + ")");
                size_t shown = 0;
                for (const auto& b : refs.blocks) {
                    if (shown++ >= 20) { console.warning("  · 그 밖 " + std::to_string(refs.blocks.size() - 20) + " 블록"); break; }
                    console.warning("  · " + KooRemapper::elemrefs::describe(b));
                }
                if (refs.unresolvedBlocks > 0) {
                    std::string kws;
                    for (const auto& kw : refs.unresolvedKeywords) kws += (kws.empty() ? "" : " · ") + kw;
                    console.warning("  · 칸 뜻을 단정하지 못한 솔리드 블록 " + std::to_string(refs.unresolvedBlocks) + " 개(" + kws +
                                    ") — 지운 사면체를 가리키는지 모른다");
                }
            }
        }
        // 나눔 절점의 *NODE TC · RC — 부모(모서리 두 끝)가 함께 막은 자유도(ModelAssembler 의 새 절점과 같은 규칙 · 2026-12-23)
        for (const auto& sn : summary.splitNodes) {
            KooRemapper::Node* n = mesh.getNode(sn[0]);
            if (!n) continue;
            const auto d = KooRemapper::newnoderefs::commonDofs({sn[1], sn[2]}, [&](int id) -> KooRemapper::newnoderefs::NodeDofs {
                const KooRemapper::Node* p = mesh.getNode(id);
                return p ? KooRemapper::newnoderefs::NodeDofs{p->tc, p->rc} : KooRemapper::newnoderefs::NodeDofs{};
            });
            n->tc = d.tc;
            n->rc = d.rc;
        }
        KFileWriter writer;
        writer.setNewline(KooRemapper::deck_newline::detect(modelOrig));   // 원본 덱의 개행
        writer.setIdFieldWidth(reader.deckFieldWidth());   // 덱이 선언한 칸 폭으로(`*KEYWORD` 도 그 폭을 선언한다)
        writer.setVerbatimShellSource(cfg.model);          // 리더가 읽은 그 덱(펼쳤으면 펼친 덱)
        if (!writer.writeFile(cfg.output, mesh, /*useMappedPositions=*/false)) {
            console.error("Failed to write output: " + writer.getErrorMessage());
            return 1;
        }
        // 리더가 읽지 않는 격자 변형 블록(솔리드 · 셸 · 두께 셸 — 2026-12-04 · D17 부터 옵션 변형 `_ORTHO` · `_DOF` · `_H20` · BETA ·
        // COMPOSITE 는 읽어 메시에서 그 키워드째 쓴다. 남은 것은 모르는 옵션 · COMPOSITE 를 다른 옵션과 쌓은 꼴)은 메시에 없다 — 산출은
        // 그대로 두고 빠진 것을 키워드 · 줄 수로 알린다(2026-11-21). 솔리드 변형은 다시 나누지도 않았다
        for (const auto& b : writer.skippedGridVariants()) {
            const bool solid = b.keyword.rfind("ELEMENT_SOLID", 0) == 0;
            console.warning(std::string("리더가 읽지 않는 ") + (solid ? "솔리드" : "셸") + " 변형 블록은 산출에 싣지 않았다 — *" +
                            b.keyword + " 블록 " + std::to_string(b.blocks) + " 개 · 데이터 줄 " + std::to_string(b.lines) +
                            (solid ? "(메시에 없어 사면체로 다시 나누지도 않았다)" : "(원본 덱에서 옮겨 붙인다)"));
        }
        console.success("Output written");
        if (const std::string w = KooRemapper::foamref::check("tetremesh", modelOrig, cfg.output); !w.empty()) console.warning(w);
        // 새 절점 가운데 나눔 절점(LocalImprove — 부모가 모서리 두 끝)은 A3-2, 그 밖(TetGen 의 새 형상 절점)은 A4. 원본 카드는 리더가 읽은 덱(펼쳤으면
        //   펼친 덱 — H3 와 같다)에서 센다
        const size_t splitMade = summary.splitNodes.size();
        const size_t shapeMade = (size_t)summary.nodesAdded > splitMade ? (size_t)summary.nodesAdded - splitMade : 0;
        if (!a4Src.empty() && shapeMade > 0) {
            const std::string w = KooRemapper::newnoderefs::newGeometryWarning("tetremesh tetgen", shapeMade,
                                                                               KooRemapper::newnoderefs::sourceRefsFile(cfg.model, a4Src));
            if (!w.empty()) console.println(w);
        }
        // ★나눔 절점(사용자 결정 A3-2 · 12-19) — 산출은 메시만이라 부모 절점 규칙(K23)으로 셈만 해 원본 카드에 더할 것을 H3 와 같은 꼴로 말한다
        if (splitMade > 0) {
            std::vector<KooRemapper::newnoderefs::Born> born;
            born.reserve(splitMade);
            for (const auto& sn : summary.splitNodes) born.push_back({sn[0], {sn[1], sn[2]}, "tetremesh localimprove", {0.5, 0.5}});
            for (const auto& l : KooRemapper::newnoderefs::pendingWarnings(cfg.model, born, [&](int id) { return mesh.getNode(id) != nullptr; }))
                console.warning(l);
        }
    }

    timer.stop();
    console.info("Total time: " + timer.elapsedString());
    return 0;
}
