#include "battery.h"
#include "battery/BatteryConfig.h"
#include "battery/BatteryIds.h"
#include "battery/BatteryWriter.h"
#include "battery/BatteryMaterials.h"
#include "battery/BatteryContacts.h"
#include "battery/BatteryControl.h"
#include "battery/BatteryMeshStacked.h"
#include "battery/BatteryMeshWound.h"
#include "battery/BatterySwelling.h"
#include "cli/ConsoleOutput.h"
#include "parser/DeckScan.h"
#include "parser/KFileReader.h"
#include "parser/OutputGuard.h"   // 단독 battery 의 덱이 설정 YAML(링크 · 철자가 달라도)을 덮지 않게
#include "util/YamlComment.h"
#include "kw_util.h"   // kw_negativeIgnoredNote — 음수를 버리는 칸의 말
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)

#include <map>
#include <set>
#include <string>
#include <vector>
#include <tuple>
#include <filesystem>
#include <fstream>
#include <limits>
#include <sstream>
#include <cstdio>
#include <cmath>
#include <algorithm>
#include <cctype>
#include <stdexcept>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/battery]]

using KooRemapper::ConsoleOutput;

// ─────────────────────────────────────────────────────────────
// YAML helpers (same pattern as hfdamp.cpp / implicit.cpp)
// ─────────────────────────────────────────────────────────────

static std::string bat_trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

static int bat_countIndent(const std::string& line) {
    int n = 0;
    while (n < (int)line.size() && line[n] == ' ') ++n;
    return n;
}

// ─────────────────────────────────────────────────────────────
// Config parser
// ─────────────────────────────────────────────────────────────

// D12(2026-12-03) — 구역마다 아는 키 표(아래 파서가 읽는 그대로). "" 은 맨 위(스칼라 키 + 구역 머리), "materials" 는 재료 이름,
//   "materials.<이름>" 은 그 재료의 칸이다. 모르는 키는 경고 한 줄 — rc 그대로
static const std::map<std::string, std::vector<std::string>>& batteryKnownKeys() {
    static const std::map<std::string, std::vector<std::string>> k = {
        {"", {"output", "model_type", "tier", "phase", "mode", "displacement", "ramp_time", "hold", "plate_gap", "airbag_fill",
              "no_pcm", "core_fill", "no_impactor", "all_shell", "solid_electrode", "solid_elform", "pouch_expand_ratio",
              "em_randles", "merge_cc", "no_thermal", "no_fixture", "termination_time", "timestep_safety", "dt2ms",
              "output_interval", "external_pressure", "dr_tolerance", "dr_endtim", "dr_factor", "dr_nrcyck", "pouch_gap",
              "core_void", "target_thickness", "layer_gap_frac", "use_dynain", "dynain_file",
              "geometry", "layer_thickness", "indenter", "ground_plate", "swelling", "contact", "materials", "pouch", "tabs",
              "pcm", "wound", "batch"}},
        {"geometry", {"cell_width", "cell_height", "n_unit_cells", "capacity"}},
        {"layer_thickness", {"al_cc", "cathode", "separator", "anode", "cu_cc", "sep_overhang", "pouch", "electrolyte_buffer"}},
        {"indenter", {"radius", "height", "offset", "cx", "cy", "n_circ", "n_radial", "type", "length", "nail_tip_length",
                      "nail_tip_radius", "nail_shaft_radius"}},
        {"ground_plate", {"thickness", "gap", "margin", "n_elem", "n_x", "n_y"}},
        {"swelling", {"enabled", "soc", "graphite_cte", "nmc_cte", "sei_enabled"}},
        {"contact", {"soft", "sofscl_base", "sofscl_power", "sst_external", "sst_self", "depth"}},
        {"materials", {"al_cc", "cu_cc", "nmc_cathode", "graphite_anode", "separator", "pouch"}},
        {"materials.al_cc", {"name", "E", "nu", "rho"}},
        {"materials.cu_cc", {"name", "E", "nu", "rho"}},
        {"materials.nmc_cathode", {"name", "rho", "G0", "G_inf", "beta", "bulk", "E_elastic", "nu_elastic", "cte_intercalation"}},
        {"materials.graphite_anode", {"name", "rho", "G0", "G_inf", "beta", "bulk", "E_elastic", "nu_elastic", "cte_intercalation"}},
        {"materials.separator", {"name", "rho", "E", "nu"}},
        {"materials.pouch", {"name", "rho", "E", "nu"}},
        {"pouch", {"r_fillet", "n_fillet_segs", "buf_x", "buf_y", "dome_cap"}},
        {"tabs", {"width", "height", "pos_x_center", "neg_x_center"}},
        {"pcm", {"width", "height", "thickness"}},
        {"wound", {"flat", "flat_ratio", "n_winds", "mandrel", "mesh_size_path", "layer_gap_frac"}},
        {"batch", {"tiers", "model_types", "phases", "phase_modes"}},
    };
    return k;
}

BatteryConfig parseBatteryConfig(const std::string& yamlFile) {
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open())
        throw std::runtime_error(f.error().empty() ? "Cannot open battery config: " + yamlFile : f.error());
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    BatteryConfig cfg;
    std::string section;   // current top-level section (geometry, materials, etc.)
    std::string subsect;   // sub-section (e.g. "al_cc" inside materials)
    // D12 — 키가 놓인 구역(맨 위 · 구역 · 재료)의 표로 본다. 표가 없는 구역(모르는 구역 머리 아래)은 구역 머리에서 한 번 알렸다
    std::set<std::string> warned;
    // layer_gap_frac — 맨 위와 wound: 아래 둘 다 받는다(2026-12-03 · 권취 스웰 예제 아홉이 wound: 아래에 적는다). 둘 다면 wound: 쪽이 이긴다
    double gapTop = 0.0, gapWound = 0.0;
    bool gapTopSet = false, gapWoundSet = false, pouchGapGiven = false;
    std::set<std::string> given;   // 적은 키 — 「구역.키」
    auto checkKey = [&](const std::string& where, const std::string& key) {
        given.insert(where.empty() ? key : where + "." + key);
        const auto& known = batteryKnownKeys();
        auto it = known.find(where);
        if (it == known.end() || KooRemapper::yamlKnownKey(key, it->second)) return;
        KooRemapper::yamlRefusePidKey("battery", key, it->second, where.empty() ? "" : where + " 아래");   // 파트를 고르는 칸 — rc 1
        if (!warned.insert(where + "\x1f" + key).second) return;
        cfg.warnings.push_back(KooRemapper::yamlUnknownKeyMessage("battery", key, it->second,
                                                                  where.empty() ? "" : where + " 아래"));
    };

    // ★batch 목록(tiers · phases · model_types · phase_modes) — 흐름 꼴 `[a, b]` 과 블록 꼴(값 없는 키 아래 `- a` 줄)을 똑같이 읽고, 빈 칸(`[0, , 1]` ·
    //   값 없는 대시 줄)과 값도 항목도 없는 키는 rc 1(2026-12-19 · 12차 RD 검토 결정 Q6 (가)). 예전엔 블록 꼴을 말없이 버렸고(model_types 는 rc 0 ·
    //   tiers · phases 는 「수로 읽지 못했다 — ''」) 빈 칸을 건너뛰었다
    auto pushBatch = [&](const std::string& key, const std::string& tok) {
        if (key == "tiers")       cfg.batch.tiers.push_back(KooRemapper::yamlReal("tiers", tok));    // 빈 칸이면 「수로 읽지 못했다 — ''」
        else if (key == "phases") cfg.batch.phases.push_back(KooRemapper::yamlInt("phases", tok));
        else {
            if (tok.empty()) throw std::runtime_error("[battery] batch." + key + " 에 빈 칸이 있다 — 칸마다 값을 적으십시오");
            (key == "model_types" ? cfg.batch.modelTypes : cfg.batch.phaseModes).push_back(tok);
        }
    };
    std::string batchList;   // 값 없는 batch 목록 키 — 그 아래 `- a` 줄을 읽는 중
    int batchItems = 0;
    auto closeBatch = [&]() {
        if (!batchList.empty() && batchItems == 0) pushBatch(batchList, "");   // 값도 항목도 없다 — 빈 칸과 같은 글로 rc 1
        batchList.clear();
    };
    std::string line;
    while (std::getline(f, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::string t = bat_trim(line);
        if (t.empty() || t[0] == '#') continue;

        int indent = bat_countIndent(line);
        if (!batchList.empty() && indent >= 2 && (t == "-" || t.rfind("- ", 0) == 0)) {
            pushBatch(batchList, KooRemapper::yamlDecodeQuotedScalar(bat_trim(KooRemapper::yamlStripComment(t.substr(1)))));
            ++batchItems;
            continue;
        }
        closeBatch();

        // Top-level keys (indent=0)
        if (indent == 0) {
            section = "";
            subsect = "";
        }

        size_t colon = t.find(':');
        if (colon == std::string::npos) continue;
        std::string key = bat_trim(t.substr(0, colon));
        // 예전엔 줄 단위로 ' #' 앞을 잘라 탭 앞 주석('stacked\t# note')은 값에 남고 따옴표 안 # 는 잘렸다
        std::string val = bat_trim(KooRemapper::yamlStripComment(t.substr(colon + 1)));

        // Detect section headers (value empty = section start)
        // ★수 칸의 빈 값(`tier:` · 구역 안의 `n_circ:`)은 구역 머리가 아니라 값을 빠뜨린 것이다 — 「<키> 를 수로 읽지 못했다」 rc 1(2026-12-13 결정
        //   「사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1」 · U4). 예전엔 이름 모를 구역 머리로 읽혀 기본값으로 돌았다. 글 · 참거짓 칸과
        //   구역 이름은 그대로 둔다
        if (val.empty()) {
            if (section == "batch" && indent == 2 &&
                (key == "tiers" || key == "phases" || key == "model_types" || key == "phase_modes")) {
                batchList = key;   // 블록 꼴 목록 — 아래 `- a` 줄(Q6)
                batchItems = 0;
                continue;
            }
            static const std::set<std::string> kNotNumber = {
                "output", "model_type", "mode", "dynain_file", "type", "name", "model_types", "phase_modes",
                "hold", "airbag_fill", "no_pcm", "core_fill", "no_impactor", "all_shell", "solid_electrode", "em_randles", "merge_cc",
                "no_thermal", "no_fixture", "core_void", "use_dynain", "enabled", "sei_enabled", "dome_cap", "flat",
                "geometry", "layer_thickness", "indenter", "ground_plate", "swelling", "contact", "materials", "tabs", "pcm",
                "wound", "batch"};   // 맨 위 pouch 는 구역 이름 · layer_thickness 의 pouch 는 수 칸(아래에서 가른다)
            const std::string where = indent == 0 ? std::string() : indent == 2 && section != "materials" ? section
                                    : indent == 4 && section == "materials" ? "materials." + subsect : std::string("\x1f");
            const auto& known = batteryKnownKeys();
            if (auto it = known.find(where); it != known.end() && KooRemapper::yamlKnownKey(key, it->second) &&
                !kNotNumber.count(key) && !(indent == 0 && key == "pouch"))
                KooRemapper::yamlReal(key, val);   // 던진다(빈 값)
            if (indent == 0) { section = key; checkKey("", key); }
            else if (indent == 2) { subsect = key; checkKey(section, key); }
            continue;
        }
        // D12 — 모르는 키는 경고 한 줄(파서가 읽는 자리 그대로 — 맨 위 · 구역의 2칸 · materials 의 4칸)
        if (indent == 0) checkKey("", key);
        else if (indent == 2 && section != "materials") checkKey(section, key);
        else if (indent == 4 && section == "materials") checkKey("materials." + subsect, key);
        // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 2026-12-03 전엔 바깥 따옴표만 벗겼다)
        val = KooRemapper::yamlDecodeQuotedScalar(val);

        // Dispatch by section
        if (indent == 0) {
            if      (key == "output")      cfg.output     = val;
            else if (key == "model_type")  cfg.modelType  = val;
            else if (key == "tier")        cfg.tier       = KooRemapper::yamlReal("tier", val);
            else if (key == "phase")       cfg.phase      = KooRemapper::yamlInt("phase", val);
            else if (key == "mode")        cfg.mode       = val;
            else if (key == "displacement") cfg.displacement = KooRemapper::yamlReal("displacement", val);
            else if (key == "ramp_time")   cfg.rampTime   = KooRemapper::yamlReal("ramp_time", val);
            else if (key == "hold")        cfg.hold       = KooRemapper::yamlBool(key, val, cfg.hold);
            else if (key == "plate_gap")   { cfg.plateGap = KooRemapper::yamlReal("plate_gap", val); cfg.plateGapGiven = true; }
            else if (key == "airbag_fill")  cfg.airbagFill  = KooRemapper::yamlBool(key, val, cfg.airbagFill);
            else if (key == "no_pcm")            cfg.noPcm            = KooRemapper::yamlBool(key, val, cfg.noPcm);
            else if (key == "core_fill")         cfg.coreFill         = KooRemapper::yamlBool(key, val, cfg.coreFill);
            else if (key == "no_impactor")       cfg.noImpactor       = KooRemapper::yamlBool(key, val, cfg.noImpactor);
            else if (key == "all_shell")          cfg.allShell         = KooRemapper::yamlBool(key, val, cfg.allShell);
            else if (key == "solid_electrode")    cfg.solidElectrode   = KooRemapper::yamlBool(key, val, cfg.solidElectrode);
            else if (key == "solid_elform")       cfg.solidElform      = KooRemapper::yamlInt("solid_elform", val);
            else if (key == "pouch_expand_ratio") cfg.pouchExpandRatio = KooRemapper::yamlReal("pouch_expand_ratio", val);
            else if (key == "em_randles")         cfg.emRandles        = KooRemapper::yamlBool(key, val, cfg.emRandles);
            else if (key == "merge_cc")           cfg.mergeCc          = KooRemapper::yamlBool(key, val, cfg.mergeCc);
            else if (key == "no_thermal")         cfg.noThermal        = KooRemapper::yamlBool(key, val, cfg.noThermal);
            else if (key == "no_fixture")         cfg.noFixture        = KooRemapper::yamlBool(key, val, cfg.noFixture);
            else if (key == "termination_time") cfg.terminationTime = KooRemapper::yamlReal("termination_time", val);
            else if (key == "timestep_safety")  cfg.tssfac          = KooRemapper::yamlReal("timestep_safety", val);
            else if (key == "dt2ms")            cfg.dt2ms           = KooRemapper::yamlReal("dt2ms", val);
            else if (key == "output_interval")  cfg.outputInterval  = KooRemapper::yamlReal("output_interval", val);
            // Bare mode / DR parameters
            else if (key == "external_pressure") cfg.externalPressure = KooRemapper::yamlReal("external_pressure", val);
            else if (key == "dr_tolerance")      cfg.drTolerance      = KooRemapper::yamlReal("dr_tolerance", val);
            else if (key == "dr_endtim")         cfg.drEndtim         = KooRemapper::yamlReal("dr_endtim", val);
            else if (key == "dr_factor")         cfg.drFactor         = KooRemapper::yamlReal("dr_factor", val);
            else if (key == "dr_nrcyck")         cfg.drNrcyck         = KooRemapper::yamlInt("dr_nrcyck", val);
            else if (key == "pouch_gap")         { cfg.pouchGap = KooRemapper::yamlReal("pouch_gap", val); pouchGapGiven = true; }
            else if (key == "core_void")         cfg.coreVoid         = KooRemapper::yamlBool(key, val, cfg.coreVoid);
            else if (key == "target_thickness")  cfg.targetThickness  = KooRemapper::yamlReal("target_thickness", val);
            else if (key == "layer_gap_frac")    { gapTop = KooRemapper::yamlReal("layer_gap_frac", val); gapTopSet = true; }
            // Phase chaining
            else if (key == "use_dynain")  cfg.useDynain  = KooRemapper::yamlBool(key, val, cfg.useDynain);
            else if (key == "dynain_file") cfg.dynainFile = val;
        }
        else if (section == "geometry" && indent == 2) {
            if      (key == "cell_width")   cfg.geo.cellWidth  = KooRemapper::yamlReal("cell_width", val);
            else if (key == "cell_height")  cfg.geo.cellHeight = KooRemapper::yamlReal("cell_height", val);
            else if (key == "n_unit_cells") cfg.geo.nUnitCells = KooRemapper::yamlInt("n_unit_cells", val);
            else if (key == "capacity")     cfg.geo.capacity   = KooRemapper::yamlReal("capacity", val);
        }
        else if (section == "layer_thickness" && indent == 2) {
            if      (key == "al_cc")        cfg.thick.alCC     = KooRemapper::yamlReal("al_cc", val);
            else if (key == "cathode")      cfg.thick.cathode  = KooRemapper::yamlReal("cathode", val);
            else if (key == "separator")    cfg.thick.separator= KooRemapper::yamlReal("separator", val);
            else if (key == "anode")        cfg.thick.anode    = KooRemapper::yamlReal("anode", val);
            else if (key == "cu_cc")        cfg.thick.cuCC     = KooRemapper::yamlReal("cu_cc", val);
            else if (key == "sep_overhang") cfg.thick.sepOverhang = KooRemapper::yamlReal("sep_overhang", val);
            else if (key == "pouch")        cfg.thick.pouch    = KooRemapper::yamlReal("pouch", val);
            else if (key == "electrolyte_buffer") cfg.thick.buffer = KooRemapper::yamlReal("electrolyte_buffer", val);
        }
        else if (section == "indenter" && indent == 2) {
            if      (key == "radius")            cfg.indenter.radius          = KooRemapper::yamlReal("radius", val);
            else if (key == "height")            cfg.indenter.height          = KooRemapper::yamlReal("height", val);
            else if (key == "offset")            { cfg.indenter.offset = KooRemapper::yamlReal("offset", val); cfg.indenter.offsetGiven = true; }
            else if (key == "cx")                cfg.indenter.cx              = KooRemapper::yamlReal("cx", val);
            else if (key == "cy")                cfg.indenter.cy              = KooRemapper::yamlReal("cy", val);
            else if (key == "n_circ")            cfg.indenter.nCirc           = KooRemapper::yamlInt("n_circ", val);
            else if (key == "n_radial")          cfg.indenter.nRadial         = KooRemapper::yamlInt("n_radial", val);
            else if (key == "type")              cfg.indenter.type            = val;
            else if (key == "length")            cfg.indenter.length          = KooRemapper::yamlReal("length", val);
            else if (key == "nail_tip_length")   cfg.indenter.nailTipLength   = KooRemapper::yamlReal("nail_tip_length", val);
            else if (key == "nail_tip_radius")   cfg.indenter.nailTipRadius   = KooRemapper::yamlReal("nail_tip_radius", val);
            else if (key == "nail_shaft_radius") cfg.indenter.nailShaftRadius = KooRemapper::yamlReal("nail_shaft_radius", val);
        }
        else if (section == "ground_plate" && indent == 2) {
            if      (key == "thickness") cfg.plate.thickness = KooRemapper::yamlReal("thickness", val);
            else if (key == "gap")       cfg.plate.gap       = KooRemapper::yamlReal("gap", val);
            else if (key == "margin")    cfg.plate.margin    = KooRemapper::yamlReal("margin", val);
            else if (key == "n_elem")    cfg.plate.nX = cfg.plate.nY = KooRemapper::yamlInt("n_elem", val);
            else if (key == "n_x")       cfg.plate.nX        = KooRemapper::yamlInt("n_x", val);
            else if (key == "n_y")       cfg.plate.nY        = KooRemapper::yamlInt("n_y", val);
        }
        else if (section == "swelling" && indent == 2) {
            // enabled — 카탈로그가 적는 키(2026-12-03 전엔 읽지 않아 D12 경고만 났고 phase 2 · swell 은 늘 켰다)
            if      (key == "enabled")     { cfg.swelling.enabled = KooRemapper::yamlBool(key, val, cfg.swelling.enabled); cfg.swelling.enabledSet = true; }
            else if (key == "soc")           cfg.swelling.soc          = KooRemapper::yamlReal("soc", val);
            else if (key == "graphite_cte")  cfg.swelling.graphiteCte  = KooRemapper::yamlReal("graphite_cte", val);
            else if (key == "nmc_cte")       cfg.swelling.nmcCte       = KooRemapper::yamlReal("nmc_cte", val);
            else if (key == "sei_enabled")   cfg.swelling.seiEnabled   = KooRemapper::yamlBool(key, val, cfg.swelling.seiEnabled);
        }
        else if (section == "contact" && indent == 2) {
            if      (key == "soft")         { cfg.contact.soft = KooRemapper::yamlInt("soft", val); cfg.contact.softGiven = true; }
            else if (key == "sofscl_base")  cfg.contact.sofscl_base = KooRemapper::yamlReal("sofscl_base", val);
            else if (key == "sofscl_power") cfg.contact.sofscl_pow  = KooRemapper::yamlReal("sofscl_power", val);
            else if (key == "sst_external") cfg.contact.sst_ext     = KooRemapper::yamlReal("sst_external", val);
            else if (key == "sst_self")     cfg.contact.sst_self    = KooRemapper::yamlReal("sst_self", val);
            else if (key == "depth") {   // 이미 엄격한 칸 — 정수 0 이상만(아래 depthText 판정 · 제 글 「contact.depth 는 정수 0 이상이다」) — 여기선 던지지 않는다
                bool ok = false;
                const long long n = KooRemapper::yamlIntegerValue(val, ok);
                cfg.contact.depth = (ok && n >= INT_MIN && n <= INT_MAX) ? static_cast<int>(n) : 0;
                cfg.contact.depthText = val;
            }
        }
        else if (section == "materials" && indent == 2) {
            subsect = key;  // al_cc / nmc_cathode / graphite_anode / etc.
        }
        else if (section == "materials" && indent == 4) {
            // Material sub-properties
            if (subsect == "al_cc") {
                if      (key == "name") cfg.matAl.name = val;
                else if (key == "E")   { cfg.matAl.E  = KooRemapper::yamlReal("E", val);  cfg.matAl.elasticGiven = true; }
                else if (key == "nu")  { cfg.matAl.nu = KooRemapper::yamlReal("nu", val); cfg.matAl.elasticGiven = true; }
                else if (key == "rho") cfg.matAl.rho = KooRemapper::yamlReal("rho", val);
            } else if (subsect == "cu_cc") {
                if      (key == "name") cfg.matCu.name = val;
                else if (key == "E")   { cfg.matCu.E  = KooRemapper::yamlReal("E", val);  cfg.matCu.elasticGiven = true; }
                else if (key == "nu")  { cfg.matCu.nu = KooRemapper::yamlReal("nu", val); cfg.matCu.elasticGiven = true; }
                else if (key == "rho") cfg.matCu.rho = KooRemapper::yamlReal("rho", val);
            } else if (subsect == "nmc_cathode") {
                if      (key == "name")  cfg.matCat.name   = val;
                else if (key == "rho")   cfg.matCat.rho    = KooRemapper::yamlReal("rho", val);
                else if (key == "G0")    cfg.matCat.G0     = KooRemapper::yamlReal("G0", val);
                else if (key == "G_inf") cfg.matCat.Ginf   = KooRemapper::yamlReal("G_inf", val);
                else if (key == "beta")  cfg.matCat.beta   = KooRemapper::yamlReal("beta", val);
                else if (key == "bulk")  cfg.matCat.bulk   = KooRemapper::yamlReal("bulk", val);
                else if (key == "E_elastic")  cfg.matCat.E_elas  = KooRemapper::yamlReal("E_elastic", val);
                else if (key == "nu_elastic") cfg.matCat.nu_elas = KooRemapper::yamlReal("nu_elastic", val);
                else if (key == "cte_intercalation") cfg.matCat.cte = KooRemapper::yamlReal("cte_intercalation", val);
            } else if (subsect == "graphite_anode") {
                if      (key == "name")  cfg.matAno.name   = val;
                else if (key == "rho")   cfg.matAno.rho    = KooRemapper::yamlReal("rho", val);
                else if (key == "G0")    cfg.matAno.G0     = KooRemapper::yamlReal("G0", val);
                else if (key == "G_inf") cfg.matAno.Ginf   = KooRemapper::yamlReal("G_inf", val);
                else if (key == "beta")  cfg.matAno.beta   = KooRemapper::yamlReal("beta", val);
                else if (key == "bulk")  cfg.matAno.bulk   = KooRemapper::yamlReal("bulk", val);
                else if (key == "E_elastic")  cfg.matAno.E_elas  = KooRemapper::yamlReal("E_elastic", val);
                else if (key == "nu_elastic") cfg.matAno.nu_elas = KooRemapper::yamlReal("nu_elastic", val);
                else if (key == "cte_intercalation") cfg.matAno.cte = KooRemapper::yamlReal("cte_intercalation", val);
            } else if (subsect == "separator") {
                if      (key == "name") cfg.matSep.name = val;
                else if (key == "rho")  cfg.matSep.rho  = KooRemapper::yamlReal("rho", val);
                else if (key == "E")    cfg.matSep.E    = KooRemapper::yamlReal("E", val);
                else if (key == "nu")   cfg.matSep.nu   = KooRemapper::yamlReal("nu", val);
            } else if (subsect == "pouch") {
                if      (key == "name") cfg.matPouch.name = val;
                else if (key == "rho")  cfg.matPouch.rho  = KooRemapper::yamlReal("rho", val);
                else if (key == "E")    cfg.matPouch.E    = KooRemapper::yamlReal("E", val);
                else if (key == "nu")   cfg.matPouch.nu   = KooRemapper::yamlReal("nu", val);
            }
        }
        else if (section == "pouch" && indent == 2) {
            if      (key == "r_fillet")       cfg.pouch.rFillet     = KooRemapper::yamlReal("r_fillet", val);
            else if (key == "n_fillet_segs")  cfg.pouch.nFilletSegs = KooRemapper::yamlInt("n_fillet_segs", val);
            else if (key == "buf_x")          cfg.pouch.bufX        = KooRemapper::yamlReal("buf_x", val);
            else if (key == "buf_y")          cfg.pouch.bufY        = KooRemapper::yamlReal("buf_y", val);
            else if (key == "dome_cap")       cfg.pouch.domeCap     = KooRemapper::yamlBool(key, val, cfg.pouch.domeCap);
        }
        else if (section == "tabs" && indent == 2) {
            if      (key == "width")          cfg.tabs.width        = KooRemapper::yamlReal("width", val);
            else if (key == "height")         cfg.tabs.height       = KooRemapper::yamlReal("height", val);
            else if (key == "pos_x_center")   cfg.tabs.posXCenter   = KooRemapper::yamlReal("pos_x_center", val);
            else if (key == "neg_x_center")   cfg.tabs.negXCenter   = KooRemapper::yamlReal("neg_x_center", val);
        }
        else if (section == "pcm" && indent == 2) {
            if      (key == "width")          cfg.pcm.width         = KooRemapper::yamlReal("width", val);
            else if (key == "height")         cfg.pcm.height        = KooRemapper::yamlReal("height", val);
            else if (key == "thickness")      cfg.pcm.thickness     = KooRemapper::yamlReal("thickness", val);
        }
        else if (section == "wound" && indent == 2) {
            if      (key == "flat")            cfg.woundFlat         = KooRemapper::yamlBool(key, val, cfg.woundFlat);
            else if (key == "flat_ratio")      cfg.woundFlatRatio    = KooRemapper::yamlReal("flat_ratio", val);
            else if (key == "n_winds")         cfg.woundNWinds       = KooRemapper::yamlInt("n_winds", val);
            else if (key == "mandrel")         cfg.woundMandrel      = KooRemapper::yamlReal("mandrel", val);
            else if (key == "mesh_size_path")  cfg.woundMeshSizePath = KooRemapper::yamlReal("mesh_size_path", val);
            // 예전엔 맨 위에서만 읽어 wound: 아래 값은 말없이 버렸다(예제 아홉의 0.1 이 0 이었다)
            else if (key == "layer_gap_frac")  { gapWound = KooRemapper::yamlReal("layer_gap_frac", val); gapWoundSet = true; }
        }
        else if (section == "batch" && indent == 2) {
            // batch.tiers / model_types / phases parsed as simple scalar for now
            // (list parsing: "[1, 2]" → split by comma)
            if (key == "tiers" || key == "model_types" || key == "phases" || key == "phase_modes") {
                // strip brackets
                std::string v = val;
                if (!v.empty() && v.front() == '[') v = v.substr(1);
                if (!v.empty() && v.back()  == ']') v.pop_back();
                // 칸은 따옴표 밖 쉼표에서만 가르고 칸마다 따옴표를 푼다(공통 규칙 · util/YamlComment.h — 예전엔 쉼표마다 갈랐고
                //   "['stacked']" 의 따옴표가 칸에 남았다 · 2026-12-03)
                std::vector<std::string> cells = KooRemapper::yamlFlowListItems(v);
                const size_t lastComma = v.find_last_of(',');
                if (cells.size() > 1 && cells.back().empty() && lastComma != std::string::npos &&
                    v.find_first_not_of(" \t", lastComma + 1) == std::string::npos)
                    cells.pop_back();   // 끝 쉼표(`[0, 1, ]`) 뒤는 칸이 아니다(YAML 흐름 목록 규칙 — 따옴표로 쓴 빈 칸 `''` 은 칸이다)
                for (const std::string& tok : cells)
                    pushBatch(key, tok);   // 빈 칸은 rc 1(Q6 — 예전엔 건너뛰었다)
            }
        }
    }

    closeBatch();   // 파일 끝의 블록 목록(Q6)

    // 집전체 — 준 E · nu 를 *MAT_JOHNSON_COOK 의 G 와 merge_cc 의 섞은 재질에도 쓴다(2026-12-23 — 예전엔 E 칸만 바뀌고 G 는 프리셋이라 등방
    // 관계가 깨진 카드였다). 주지 않으면 G 는 프리셋 그대로고 섞은 값도 예전과 같다
    for (BatteryMatCC* m : {&cfg.matAl, static_cast<BatteryMatCC*>(&cfg.matCu)})
        if (m->elasticGiven) m->G = m->E / (2.0 * (1.0 + m->nu));
    const double cc = cfg.thick.cuCC + cfg.thick.alCC;
    cfg.matCuAl.mix(cfg.matCu, cfg.matAl, cc > 0.0 ? cfg.thick.cuCC / cc : 0.4);

    // layer_gap_frac — wound: 아래 값이 이긴다. 둘 다 적었고 값이 다르면 어느 쪽을 썼는지 알린다(rc 그대로)
    if (gapWoundSet) {
        if (gapTopSet && gapTop != gapWound) {
            char buf[160];
            snprintf(buf, sizeof(buf), "%g", gapTop);
            std::string top = buf;
            snprintf(buf, sizeof(buf), "%g", gapWound);
            cfg.warnings.push_back("[battery] layer_gap_frac 을 맨 위(" + top + ")와 wound: 아래(" + buf +
                                   ") 둘 다 다른 값으로 적었다 — wound: 아래 값 " + buf + " 를 쓴다");
        }
        cfg.layerGapFrac = gapWound;
    } else if (gapTopSet) {
        cfg.layerGapFrac = gapTop;
    }

    // Phase 2 swelling: enable if phase==2 — ★swelling.enabled 를 적었으면 그 값이 이긴다(2026-12-03 · 사용자 결정 「모두 읽게 고친다」).
    //   예전엔 enabled 를 읽지 않아 phase 2 · mode: swell 은 늘 켜고 그 밖은 늘 껐다
    if (cfg.phase == 2 && !cfg.swelling.enabledSet) {
        cfg.swelling.enabled = true;
    }

    // 사용자가 적은 값 — batch.phase_modes 판은 이것에서 고정구를 다시 셈한다(generateBatch · 3차 6판)
    cfg.userNoFixture  = cfg.noFixture;
    cfg.userNoPcm      = cfg.noPcm;
    cfg.userNoImpactor = cfg.noImpactor;

    // bare/swell mode: fixture-free DR equilibration mesh
    if (cfg.mode == "bare" || cfg.mode == "swell") {
        cfg.noFixture = true;
    }

    // swell mode: initial strain + DR — enable swelling(적은 enabled 가 이긴다 — 위와 같다)
    if (cfg.mode == "swell" && !cfg.swelling.enabledSet) {
        cfg.swelling.enabled = true;
    }
    // enabled: true 를 적었는데 스웰링을 쓰는 덱(phase 2 · mode: swell)이 하나도 없으면 쓰이지 않는다 — 알린다(rc 그대로).
    //   batch 면 phases · phase_modes 의 조합 가운데 하나라도 그 꼴이면 그 덱에 쓰인다
    if (cfg.swelling.enabledSet && cfg.swelling.enabled) {
        bool applies = (cfg.phase == 2 || cfg.mode == "swell");
        for (int ph : cfg.batch.phases) applies = applies || ph == 2;
        for (const auto& m : cfg.batch.phaseModes) applies = applies || m == "swell";
        if (!applies)
            cfg.warnings.push_back("[battery] swelling.enabled: true 는 phase 2 나 mode: swell 덱에서만 쓰인다 — 이 설정(phase " +
                                   std::to_string(cfg.phase) + " · mode " + cfg.mode + ")의 덱에는 스웰링 카드가 없다");
    }

    {   // 음수를 버리는 칸 — 쓰지 않는다고 말한다(2026-12-26)
        std::string neg;
        kw_addNegative(neg, "pouch_expand_ratio", cfg.pouchExpandRatio);
        kw_addNegative(neg, "target_thickness", cfg.targetThickness);
        kw_addNegative(neg, "geometry.capacity", cfg.geo.capacity);
        if (!neg.empty())
            cfg.warnings.push_back(kw_negativeIgnoredNote("battery", neg, "덱을 짓는다(파우치 초기 응력 없음 · 층 수는 n_unit_cells · n_winds 그대로)"));
    }

    // 쓰는 덱이 없는 값 — 알린다(rc 그대로 · 2026-12-26 — 예전엔 말없이 버렸다). batch.model_types 를 적었으면 그 목록이 덱의 꼴이다
    const auto& kinds = cfg.batch.modelTypes;
    if (kinds.empty() ? cfg.modelType == "wound" : std::all_of(kinds.begin(), kinds.end(), [](const std::string& m) { return m == "wound"; })) {
        if (cfg.pouchExpandRatio > 0.0)
            cfg.warnings.push_back("[battery] pouch_expand_ratio 는 적층(model_type: stacked) 덱에서만 쓰인다 — 권취(wound) 덱의 파우치에는 초기 응력이 없다");
        if (cfg.mergeCc)
            cfg.warnings.push_back("[battery] merge_cc 는 적층(model_type: stacked) 덱에서만 쓰인다 — 권취(wound) 덱의 집전체는 합치지 않았다");
    }
    {
        const auto all = [&](const std::string& kind) { return kinds.empty() ? cfg.modelType == kind : std::all_of(kinds.begin(), kinds.end(), [&](const std::string& m) { return m == kind; }); };
        const auto say = [&](const std::string& made, const std::string& other, std::initializer_list<const char*> keys) {
            std::string unused;
            for (const char* k : keys) if (given.count(k)) unused += (unused.empty() ? "" : " · ") + std::string(k);
            if (!unused.empty()) cfg.warnings.push_back("[battery] " + unused + " 은 " + made + " 덱에 쓰이지 않는다 — " + other + " 덱의 값이다");
        };
        if (all("wound")) say("권취(wound)", "적층(stacked)", {"pouch.buf_x", "pouch.buf_y", "pouch.dome_cap", "pouch.n_fillet_segs"});
        if (all("stacked")) say("적층(stacked)", "권취(wound)", {"core_fill", "core_void", "layer_gap_frac", "wound.flat", "wound.flat_ratio", "wound.n_winds", "wound.mandrel", "wound.mesh_size_path", "wound.layer_gap_frac"});
    }
    if (pouchGapGiven)
        cfg.warnings.push_back("[battery] pouch_gap 은 쓰이지 않는다 — 어느 덱도 이 값으로 달라지지 않는다");

    // no_fixture: implies no_pcm + no_impactor + no tabs
    if (cfg.noFixture) {
        cfg.noPcm      = true;
        cfg.noImpactor = true;
    }

    // n_unit_cells from capacity if given
    if (cfg.geo.capacity > 0.0) {
        double area_cm2 = (cfg.geo.cellWidth / 10.0) * (cfg.geo.cellHeight / 10.0);
        double capPerUC = cfg.geo.arealCap * area_cm2 * 2.0;
        cfg.geo.nUnitCells = std::max(1, (int)std::round(cfg.geo.capacity * 1000.0 / capPerUC));
    }

    // Auto-sizing: derive n_winds or n_unit_cells from target jellyroll thickness
    if (cfg.targetThickness > 0.0) {
        const auto& t = cfg.thick;
        if (cfg.modelType == "wound") {
            // wound unit cell: Al + cathode (1-side) + sep + anode (1-side) + Cu
            double uc = t.alCC + t.cathode + t.separator + t.anode + t.cuCC;
            if (uc > 0.0)
                cfg.woundNWinds = std::max(1, (int)std::round(cfg.targetThickness / uc));
        } else {
            // stacked unit cell: Al + 2×cathode + 2×sep + 2×anode + Cu (double-sided)
            double uc = t.alCC + 2.0*t.cathode + 2.0*t.separator + 2.0*t.anode + t.cuCC;
            if (uc > 0.0)
                cfg.geo.nUnitCells = std::max(1, (int)std::round(cfg.targetThickness / uc));
        }
    }

    // merge_cc 는 이웃한 단위셀의 집전체를 합친다 — 하나뿐이면 합칠 것이 없다(2026-12-28 — 예전엔 말없이 쓰이지 않는 재질 카드만 적었다)
    if (cfg.mergeCc && cfg.geo.nUnitCells == 1 && (kinds.empty() ? cfg.modelType != "wound" : std::any_of(kinds.begin(), kinds.end(), [](const std::string& m) { return m != "wound"; })))
        cfg.warnings.push_back("[battery] merge_cc 는 쓰이지 않는다 — 적층 덱의 단위셀이 하나라 합칠 집전체(이웃한 단위셀의 사이)가 없다");

    return cfg;
}

// ─────────────────────────────────────────────────────────────
// Single K-file generator
// ─────────────────────────────────────────────────────────────

// 덱 이름 규칙 하나 — 쓰기 관문(assemble 의 battery 처리)이 쓰기 전에 같은 이름으로 견준다(2026-11-07)
std::string batteryKFilePath(const BatteryConfig& cfg) {
    const std::string phaseSuffix = (cfg.phase == 2) ? "_phase2" : "_phase1";
    const std::string typePart = cfg.nameWithModelType ? "_" + cfg.modelType : std::string();
    return cfg.output + typePart + batteryTierSuffix(cfg.tier) + phaseSuffix + ".k";
}

std::string batteryDynainSkipWarning(const BatteryConfig& cfg) {
    if (!cfg.useDynain || !cfg.dynainFile.empty()) return "";
    return "[battery] use_dynain: true 인데 dynain_file 이 비어 「" + batteryKFilePath(cfg) +
           "」 에 *INCLUDE_DYNAIN 을 쓰지 않았다 — 앞 단계 실행의 dynain 이름을 dynain_file 에 적어라(이름을 스스로 짓는 것은 "
           "batch.phases 에 1 과 2 가 다 있을 때 뒤 phase 뿐이다)";
}

std::string batteryDynainPath(const BatteryConfig& cfg, const std::string& deckDir) {
    return cfg.useDynain ? KooRemapper::deckscan::joinPath(deckDir, cfg.dynainFile) : std::string();
}

// LS-DYNA 는 dynain 의 절점 자리에서 시작하는데 압입자는 부풀기 전 모양에서 처음 틈만큼 떨어져 있다 — 부푼 양이 틈보다 크면 겹친다
std::vector<std::string> batteryDynainOverlapWarnings(const BatteryConfig& cfg, const std::string& deckText, const std::string& deckDir) {
    const std::string path = batteryDynainPath(cfg, deckDir);
    std::error_code ec;
    if (path.empty() || !batteryBuildsImpactor(cfg) || !std::filesystem::is_regular_file(path, ec)) return {};
    KooRemapper::Mesh deck, prev;
    try {
        std::vector<std::string> lines;
        std::istringstream in(deckText);
        for (std::string l; std::getline(in, l);) lines.push_back(l);
        deck = KooRemapper::KFileReader().readLines(lines, "battery");
        prev = KooRemapper::KFileReader().readFile(path);
    } catch (const std::exception&) { return {}; }

    std::set<int> impactor, pouch, plate;
    for (const auto& [eid, e] : deck.elements) {
        (void)eid;
        const bool isPouch = cfg.modelType == "wound" ? e.partId == PID_W_POUCH_SIDE
                                                      : e.partId == PID_POUCH_TOP || e.partId == PID_POUCH_BOTTOM || e.partId == PID_POUCH_SIDE;
        if (isPouch || e.partId == PID_INDENTER || e.partId == PID_GROUND) (isPouch ? pouch : e.partId == PID_GROUND ? plate : impactor).insert(e.nodeIds.begin(), e.nodeIds.end());
    }
    struct At { double axis, u, v; };   // 누르는 축의 자리와 그 면 안의 자리 — dent 는 Z, side 는 X
    auto place = [&](const std::set<int>& ids) {
        std::vector<At> out;
        for (int n : ids) {
            const KooRemapper::Node* p = prev.getNode(n);
            if (!p) p = deck.getNode(n);
            if (!p) continue;   // 셸의 빈 칸(0)
            const auto& q = p->position;
            out.push_back(cfg.mode == "dent" ? At{q.z, q.x, q.y} : At{q.x, q.y, q.z});
        }
        return out;
    };
    for (int n : impactor) if (prev.getNode(n)) return {};   // 앞 판도 눌렀다 — 압입자와 셀이 그 실행의 자리에서 이어진다
    const auto tool = place(impactor), skin = place(pouch);
    double front = std::numeric_limits<double>::max(), over = 0.0;
    for (const At& t : tool) front = std::min(front, t.axis);
    for (const At& t : tool) {
        if (t.axis > front + 1e-6) continue;   // 압입자의 앞면만
        auto away = [&](const At& s) { return std::hypot(s.u - t.u, s.v - t.v); };
        double reach = std::numeric_limits<double>::max();
        for (const At& s : skin) reach = std::min(reach, away(s));
        reach = std::max(reach * 1.0001, batteryMeshSize(cfg.tier));   // 앞면 절점의 둘레 — 격자가 성기면 가장 가까운 절점까지
        for (const At& s : skin) if (away(s) <= reach) over = std::max(over, s.axis + cfg.thick.pouch / 2.0 - front);
    }
    std::vector<std::string> said;
    char buf[600];
    if (over >= 1e-4) {
        snprintf(buf, sizeof(buf), "[battery] dynain_file 「%s」 의 부푼 파우치가 압입자의 앞면을 %.3g mm 넘어와 있다(처음 틈 %.4g) — 압입자와 겹친 채로 시작한다. %s 을 %.4g 보다 크게 적는다",
                 cfg.dynainFile.c_str(), over, batteryIndenterGap(cfg), cfg.indenter.offsetGiven ? "indenter.offset" : "plate_gap", batteryIndenterGap(cfg) + over);
        said.push_back(buf);
    }
    if (cfg.mode == "dent" && !plate.empty() && !skin.empty()) {   // 바닥판은 셀보다 넓다 — 가장 낮은 자리만 잰다. side 의 바닥판은 셀과 닿지 않는다(접촉이 없다)
        double top = std::numeric_limits<double>::lowest(), low = std::numeric_limits<double>::max();
        for (const At& t : place(plate)) top = std::max(top, t.axis);
        for (const At& s : skin) low = std::min(low, s.axis);
        const double sunk = top - (low - cfg.thick.pouch / 2.0);
        if (sunk >= 1e-4) {
            snprintf(buf, sizeof(buf), "[battery] dynain_file 「%s」 의 부푼 파우치가 바닥판의 윗면을 %.3g mm 넘어와 있다(바닥판 틈 %.4g) — 바닥판과 겹친 채로 시작한다. ground_plate.gap 을 %.4g 보다 크게 적는다",
                     cfg.dynainFile.c_str(), sunk, cfg.plate.gap, cfg.plate.gap + sunk);
            said.push_back(buf);
        }
    }
    return said;
}

// 배터리 덱 글자를 메모리에 짓는다 — 파일은 쓰지 않는다(2026-11-08 · assemble 이 번호를 옮긴 뒤 쓴다). `what` 은 「Generating:」
// 줄의 이름(쓸 경로 · 주 덱에 펼친다는 말), 「Done. …」 줄은 `done` 에 둔다(부르는 쪽이 쓴 뒤에 찍는다). 모르는 model_type 이면 false
static bool buildBatteryDeck(const BatteryConfig& cfg, ConsoleOutput& console, const std::string& what,
                             std::string& text, std::string& done) {
    console.println("[battery] Generating: " + what);
    console.println("[battery]   model_type : " + cfg.modelType);
    {
        char buf[64];
        snprintf(buf, sizeof(buf), "%.1f", cfg.tier);
        console.println(std::string("[battery]   tier       : ") + buf);
        snprintf(buf, sizeof(buf), "%d", cfg.phase);
        console.println(std::string("[battery]   phase      : ") + buf);
        if (cfg.modelType == "wound") {
            snprintf(buf, sizeof(buf), "%d", cfg.woundNWinds);
            console.println(std::string("[battery]   n_winds    : ") + buf);
            if (cfg.targetThickness > 0.0) {
                const auto& t = cfg.thick;
                double uc = t.alCC + t.cathode + t.separator + t.anode + t.cuCC;
                snprintf(buf, sizeof(buf), "%.3f", uc * cfg.woundNWinds);
                console.println(std::string("[battery]   jelly_thk  : ") + buf + " mm");
            }
        } else {
            snprintf(buf, sizeof(buf), "%d", cfg.geo.nUnitCells);
            console.println(std::string("[battery]   n_uc       : ") + buf);
            if (cfg.targetThickness > 0.0) {
                const auto& t = cfg.thick;
                double uc = t.alCC + 2.0*t.cathode + 2.0*t.separator + 2.0*t.anode + t.cuCC;
                snprintf(buf, sizeof(buf), "%.3f", uc * cfg.geo.nUnitCells);
                console.println(std::string("[battery]   jelly_thk  : ") + buf + " mm");
            }
        }
    }

    // ★mode 는 dent · side · bare · swell 넷뿐이다(카탈로그의 enum · 3차 5판 L-07) — 모르는 값(`nail` 등)이면 적층은 압입자 · 바닥판을
    //   짓지 않은 채 그 세트를 묶었고(rc 0 · 없는 세트), 권취는 옆 압입자를 짓고도 움직이지 않는 덱을 냈다. phase_modes 의 값도 여기서 잰다
    if (cfg.mode != "dent" && cfg.mode != "side" && cfg.mode != "bare" && cfg.mode != "swell") {
        console.error("[battery] 모르는 mode: " + cfg.mode + " (dent · side · bare · swell 가운데 하나) — 못 압입자는 mode: side 에 "
                      "indenter: type: nail 이다");
        return false;
    }
    // ★개수 칸은 그 몸을 지을 수 있는 값이어야 한다(2026-12-28) — 예전엔 층 · 압입자 · 바닥판이 요소 없는 파트로 남거나 접촉이 없는 파트를 가리킨 덱을 rc 0 으로 냈고, 압입자의 음수는
    //   셈하지 못해 이름 없는 오류로 죽었다. 그 칸을 쓰는 덱에서만 잰다. capacity · target_thickness 로 셈한 개수는 늘 1 이상이다
    {
        const bool wound = cfg.modelType == "wound", stacked = cfg.modelType == "stacked", presses = batteryBuildsImpactor(cfg);
        const bool sideNail = cfg.mode == "side" && cfg.indenter.type == "nail";   // 못의 반지름 층은 n_radial 로 정하지 않는다
        const struct { bool used; const char* key; int value, least; const char* why; } counts[] = {
            {stacked, "geometry.n_unit_cells", cfg.geo.nUnitCells, 1, "셀에 층이 하나도 없다"},
            {wound, "wound.n_winds", cfg.woundNWinds, 1, "감은 층이 하나도 없다"},
            {presses, "indenter.n_circ", cfg.indenter.nCirc, 3, "압입자의 단면이 면을 이루지 못한다"},
            {presses && !sideNail, "indenter.n_radial", cfg.indenter.nRadial, 1, "압입자에 요소가 없다"},
            {stacked && presses, "ground_plate.n_x(n_elem)", cfg.plate.nX, 1, "바닥판에 요소가 없다"},
            {stacked && presses, "ground_plate.n_y(n_elem)", cfg.plate.nY, 1, "바닥판에 요소가 없다"},
            {stacked, "pouch.n_fillet_segs", cfg.pouch.nFilletSegs, 1, "파우치 모서리의 절점 자리를 셈하지 못한다"},
        };
        for (const auto& c : counts)
            if (c.used && c.value < c.least) {
                console.error(std::string("[battery] ") + c.key + " 는 " + std::to_string(c.least) + " 이상이어야 한다(적은 값 " + std::to_string(c.value) + ") — " + c.why);
                return false;
            }
    }
    // ★시간이 늘지 않는 하중 곡선은 쓰지 않는다 — 온도(2026-12-24)와 bare 의 외압은 해석 시간의 앞 절반에, 압입은 ramp_time 동안 오른다. 0 이하면 같은 시각이 두 번이거나
    //   시간이 거꾸로 간다(전엔 bare 의 외압과 온도로 부풀리지 않는 압입을 재지 않아 그 곡선을 rc 0 으로 냈다)
    {
        const bool heats = batterySwellsByTemperature(cfg) && !cfg.swellHeld;
        char buf[400];
        if ((heats || cfg.mode == "bare") && !(batteryEndTime(cfg) > 0.0)) {
            if (heats)
                snprintf(buf, sizeof(buf), "[battery] 온도로 부풀리는 덱(mode: swell · use_dynain 이 아닌 phase: 2)은 %s 이 0 보다 커야 한다(적은 값 %g) — 온도를 그 앞 절반에 0 에서 1 로 올린다",
                         batteryEndTimeKey(cfg), batteryEndTime(cfg));
            else
                snprintf(buf, sizeof(buf), "[battery] mode: bare 는 dr_endtim 이 0 보다 커야 한다(적은 값 %g) — 외압을 그 앞 절반에 0 에서 external_pressure 로 올린다", cfg.drEndtim);
            console.error(buf);
            return false;
        }
        if (batteryBuildsImpactor(cfg) && !(cfg.rampTime > (heats ? 1e-6 * cfg.terminationTime : 0.0))) {   // 곡선의 시간은 일곱 자리로 적는다 — 뒤 절반에 누르는 덱은 그보다 짧으면 같은 시각이 두 번이다
            if (heats)
                snprintf(buf, sizeof(buf), "[battery] use_dynain 이 아닌 phase: 2 는 ramp_time 이 0 보다 커야 한다(적은 값 %g · termination_time 의 백만 분의 일보다 길게) — 압입 곡선의 시간이 늘지 않는다",
                         cfg.rampTime);
            else
                snprintf(buf, sizeof(buf), "[battery] mode: %s 는 ramp_time 이 0 보다 커야 한다(적은 값 %g) — 압입 곡선의 시간이 늘지 않는다", cfg.mode.c_str(), cfg.rampTime);
            console.error(buf);
            return false;
        }
        if (!heats && batteryBuildsImpactor(cfg) && cfg.rampTime > cfg.terminationTime) {   // 예전엔 말이 없었다(2026-12-26)
            snprintf(buf, sizeof(buf), "[battery] ramp_time %g 이 termination_time %g 보다 길다 — 해석이 끝날 때까지 displacement 의 %.0f%% 만 누른다", cfg.rampTime, cfg.terminationTime,
                     100.0 * cfg.terminationTime / cfg.rampTime);
            console.warning(buf);
        }
        if (heats && batteryBuildsImpactor(cfg) && batteryPressTime(cfg) < cfg.rampTime) {
            snprintf(buf, sizeof(buf), "[battery] ramp_time %g 이 압입에 쓰는 뒤 절반 %g(termination_time %g)보다 길어 %g 로 줄였다 — 압입이 %.3g 배 빨라진다. 적은 속도로 누르려면 termination_time 을 %g 로 적는다",
                     cfg.rampTime, batteryPressTime(cfg), cfg.terminationTime, batteryPressTime(cfg), cfg.rampTime / batteryPressTime(cfg), 2.0 * cfg.rampTime);
            console.warning(buf);
        }
    }
    // 처음 틈 — plate_gap 과 indenter.offset 은 같은 것이다. offset 이 이긴다. 둘 다 적었고 값이 다르면 어느 쪽을 썼는지, 0 보다 작으면 겹친다고 말한다
    //   (2026-12-24 · 압입자를 짓는 덱에서만)
    if (batteryBuildsImpactor(cfg)) {
        char buf[400];
        if (cfg.plateGapGiven && cfg.indenter.offsetGiven && cfg.plateGap != cfg.indenter.offset) {
            snprintf(buf, sizeof(buf), "[battery] 압입자의 처음 틈을 plate_gap(%.9g)과 indenter.offset(%.9g) 둘 다 다른 값으로 적었다 — indenter.offset 의 %.9g 을 쓴다",
                     cfg.plateGap, cfg.indenter.offset, cfg.indenter.offset);
            console.warning(buf);
        }
        if (batteryIndenterGap(cfg) < 0.0) {
            snprintf(buf, sizeof(buf), "[battery] 압입자의 처음 틈이 %.9g 이다 — 압입자가 셀과 겹친 채로 시작한다", batteryIndenterGap(cfg));
            console.warning(buf);
        }
        // dent 의 받침은 바닥판이다(2026-12-27) — 셀이 통째로 밀리는 거리가 바닥판까지의 틈을 넘지 않으면 압입이 끝날 때까지 받치는 것이 없다.
        //   그 틈은 적층 · 권취 모두 파우치의 바깥 면에서 잰다(2026-12-28 — 예전 권취는 중심면에서 재어 두께의 절반만큼 좁았다)
        const double push = std::fabs(cfg.displacement) - batteryIndenterGap(cfg);
        if (cfg.mode == "dent" && cfg.plate.gap < 0.0) {
            snprintf(buf, sizeof(buf), "[battery] 셀 바깥 면과 바닥판의 틈이 %.9g 이다(ground_plate.gap) — 바닥판이 셀과 겹친 채로 시작한다", cfg.plate.gap);
            console.warning(buf);
        }
        if (cfg.mode == "dent" && push > 0.0 && cfg.plate.gap >= push) {
            snprintf(buf, sizeof(buf), "[battery] 셀 바깥 면과 바닥판의 틈 %.9g(ground_plate.gap)이 압입자가 셀에 닿은 뒤 미는 거리(%.9g)보다 짧지 않다 — 셀이 바닥판에 닿기 전에 압입이 "
                     "끝나 받치는 것이 없다. ground_plate.gap 을 줄이거나 displacement 를 늘린다", cfg.plate.gap, push);
            console.warning(buf);
        }
    }
    // ★contact.depth 는 자동 접촉 Card A 의 DEPTH 칸에 쓴다(2026-11-22 · 3차 6판 · 사용자 결정 — 예전엔 읽기만 하고 늘 5). Vol_I 형 I 다 —
    //   음수는 하중 곡선 번호(이 덱에 없다)고, 정수가 아닌 값은 예전 읽기로 0 이 되었다. 정수 0 이상만 받는다(0 은 LS-DYNA 기본)
    if (!cfg.contact.depthText.empty()) {
        const std::string& t = cfg.contact.depthText;
        bool digits = t.size() <= 9 && std::all_of(t.begin(), t.end(), [](unsigned char ch) { return std::isdigit(ch) != 0; });
        if (!digits) {
            console.error("[battery] contact.depth 는 정수 0 이상이다(자동 접촉 Card A 의 DEPTH · 음수는 하중 곡선 번호라 받지 않는다): " + t);
            return false;
        }
    }
    // contact.soft 는 접촉마다 달라 키 하나로 정하지 않는다 — 읽기만 두고 적으면 알린다(사용자 결정)
    if (cfg.contact.softGiven)
        console.warning("[battery] contact.soft 는 덱에 쓰지 않는다 — SOFT 는 접촉마다 정한다(면 대 면 1 · 셀 자기 접촉 2)");

    // ── Wound model ──────────────────────────────────────────
    if (cfg.modelType == "wound") {
        std::ostringstream out;
        out << "$ KooRemapper battery — generated model\n"
            << "$ model_type      : wound\n"
            << "$ tier            : " << cfg.tier << "\n"
            << "$ phase           : " << cfg.phase << "\n"
            << "$ n_winds         : " << cfg.woundNWinds << "\n"
            << "$ solid_electrode : " << (cfg.solidElectrode ? "true" : "false") << "\n"
            << "$ airbag_fill     : " << (cfg.airbagFill     ? "true" : "false") << "\n"
            << "*KEYWORD\n";

        // Dynain restart: initial deformed geometry + stress/strain state
        if (cfg.useDynain && !cfg.dynainFile.empty()) {
            out << "$ ── Dynain: deformed initial positions + stress/strain state ──\n"
                << "*INCLUDE_DYNAIN\n"
                << cfg.dynainFile << "\n";
        }

        bat::writeSections_Wound(out, cfg);
        bat::writeMaterials(out, cfg);
        bat::MeshStats stats = bat::writeMeshWound(out, cfg);
        for (const auto& w : stats.warnings) console.warning(w);
        bat::writeControlCards(out, cfg);
        bat::writeBoundaryCards(out, cfg);
        bat::writeCurves(out, cfg);
        bat::writeDatabaseCards(out, cfg);

        // 부풂 — 적층과 같은 덱에 같은 카드(2026-12-04 사용자 결정 「적층과 맞춘다」)
        if (batterySwellsByTemperature(cfg)) {
            std::vector<int> catPids = {PID_W_CAT};
            std::vector<int> anoPids = {PID_W_ANO};
            bat::writeSwellingThermal(out, cfg, catPids, anoPids, stats.nNodes);
            console.println("[battery]   swelling: thermal expansion (wound)");
        }

        out << "*END\n";
        text = out.str();

        char sbuf[128];
        snprintf(sbuf, sizeof(sbuf),
                 "[battery] Done. Nodes=%d Shells=%d Solids=%d",
                 stats.nNodes, stats.nShells, stats.nSolids);
        done = sbuf;
        return true;
    }

    if (cfg.modelType != "stacked") {
        console.error("[battery] Unknown model_type: " + cfg.modelType +
                      " (supported: stacked, wound)");
        return false;
    }

    // ★탭이 셀과 겹쳐야 한다(2026-11-08) — 탭 줄은 셀 위 가장자리(+Y) 격자 열에서 뻗는다. 셀 밖 탭(기본 중심 17.5 · 52.5 는 폭 70
    //   셀 기준)은 격자 밖 절점 번호를 읽어 덱에 없는 절점을 가리켰다(rc 0)
    if (!cfg.noPcm) {
        const auto& tb = cfg.tabs;
        for (const auto& [name, key, c] : {std::make_tuple("양극", "pos_x_center", tb.posXCenter),
                                           std::make_tuple("음극", "neg_x_center", tb.negXCenter)}) {
            const double lo = c - tb.width / 2.0, hi = c + tb.width / 2.0;
            if (hi > 0.0 && lo < cfg.geo.cellWidth) continue;
            char buf[320];
            snprintf(buf, sizeof(buf),
                     "[battery] %s 탭(tabs.%s %g · width %g → x %g~%g)이 셀(cell_width %g) 밖이다 — 탭 줄을 지을 격자 열이 없다. "
                     "tabs.pos_x_center · neg_x_center 를 셀 안으로 주라(기본 17.5 · 52.5 는 폭 70 셀 기준) — 아무 파일도 쓰지 않았다",
                     name, key, c, tb.width, lo, hi, cfg.geo.cellWidth);
            console.error(buf);
            return false;
        }
    }

    // ── Stacked model ─────────────────────────────────────────
    // Build K-file in memory
    std::ostringstream out;

    out << "$ KooRemapper battery — generated model\n"
        << "$ model_type : " << cfg.modelType << "\n"
        << "$ tier       : " << cfg.tier << "\n"
        << "$ phase      : " << cfg.phase << "\n"
        << "$ n_uc       : " << cfg.geo.nUnitCells << "\n"
        << "*KEYWORD\n";

    // Dynain restart: initial deformed geometry + stress/strain state
    if (cfg.useDynain && !cfg.dynainFile.empty()) {
        out << "$ ── Dynain: deformed initial positions + stress/strain state ──\n"
            << "*INCLUDE_DYNAIN\n"
            << cfg.dynainFile << "\n";
    }

    // 1. Sections + hourglass
    bat::writeSections_Phase1(out, cfg);

    // 2. Materials
    bat::writeMaterials(out, cfg);

    // 3. Mesh (nodes + elements + parts + sets)
    bat::MeshStats stats = bat::writeMeshStacked(out, cfg);
    for (const auto& w : stats.warnings) console.warning(w);

    // 4. Contacts
    std::vector<int> cellPids;   // populated inside writeContacts via SID_PART_CELL
    bat::writeContacts(out, cfg, cfg.geo.nUnitCells, cellPids);

    // 5. Control cards
    bat::writeControlCards(out, cfg);

    // 6. Boundary + curves
    bat::writeBoundaryCards(out, cfg);
    bat::writeCurves(out, cfg);

    // 7. Database
    bat::writeDatabaseCards(out, cfg);

    // 8. Swelling: MAT_ADD_THERMAL_EXPANSION + LOAD_THERMAL_VARIABLE (structural deformation)
    if (batterySwellsByTemperature(cfg)) {
        // Thermal expansion approach: MAT_ADD_THERMAL_EXPANSION + LOAD_THERMAL_VARIABLE
        // Build PID lists for cathode and anode
        std::vector<int> catPids, anoPids;
        if (cfg.modelType == "stacked") {
            for (int uc = 0; uc < cfg.geo.nUnitCells; ++uc) {
                catPids.push_back(bat_pid_stacked(uc, LT_CAT));
                anoPids.push_back(bat_pid_stacked(uc, LT_ANO));
            }
        } else {
            catPids.push_back(PID_W_CAT);
            anoPids.push_back(PID_W_ANO);
        }
        bat::writeSwellingThermal(out, cfg, catPids, anoPids, stats.nNodes);

        char buf[64];
        catPids.insert(catPids.end(), anoPids.begin(), anoPids.end());
        snprintf(buf, sizeof(buf), "%d", bat::countSwellElements(out.str(), catPids));
        console.println(std::string("[battery]   swelling elements : ") + buf);
    }

    out << "*END\n";
    text = out.str();

    {
        char buf[128];
        snprintf(buf, sizeof(buf),
                 "[battery] Done. Nodes=%d Shells=%d Solids=%d TotalZ=%.4fmm",
                 stats.nNodes, stats.nShells, stats.nSolids, stats.totalZ);
        done = buf;
    }
    return true;
}

bool writeBatteryKFileText(const std::string& path, const std::string& text, ConsoleOutput& console) {
    std::ofstream f(path);
    if (!f.is_open()) {
        console.error("[battery] Cannot write output: " + path);
        return false;
    }
    f << text;
    f.close();
    if (f.fail()) {
        console.error("[battery] Cannot write output: " + path);
        return false;
    }
    return true;
}

std::string generateBatteryKFile(const BatteryConfig& cfg,
                                  ConsoleOutput& console) {
    const std::string outPath = batteryKFilePath(cfg);
    std::string text, done;
    if (!buildBatteryDeck(cfg, console, outPath, text, done)) return "";
    for (const std::string& w : batteryDynainOverlapWarnings(cfg, text, KooRemapper::deckscan::dirOf(outPath))) console.warning(w);
    if (!writeBatteryKFileText(outPath, text, console)) return "";
    console.println(done);
    return outPath;
}

bool buildBatteryKFileText(const BatteryConfig& cfg, ConsoleOutput& console, const std::string& what, std::string& text) {
    std::string done;
    if (!buildBatteryDeck(cfg, console, what, text, done)) return false;
    console.println(done);
    return true;
}

// ─────────────────────────────────────────────────────────────
// Batch generation
// ─────────────────────────────────────────────────────────────
// ★두 조합이 같은 파일 이름이면 쓰기 전에 거절한다(2026-11-07) — 이름(`<output><tier>_phase{1|2}.k`)에 모델 종류가 없고 tier 는
//   다섯 칸으로 묶이고 phase 2 가 아니면 모두 _phase1 이라, 예전엔 [stacked, wound] · tiers [0, 0.2] · phases [1, 3] 이 앞 조합의
//   덱을 조용히 덮고 rc 0 이었다. 이름 규칙(문서에 적힌 것)은 바꾸지 않는다.
static int generateBatch(const BatteryConfig& baseCfg,
                         ConsoleOutput& console) {
    const auto& batch = baseCfg.batch;

    std::vector<double> tiers    = batch.tiers.empty()
                                   ? std::vector<double>{baseCfg.tier}
                                   : batch.tiers;
    std::vector<std::string> mts = batch.modelTypes.empty()
                                   ? std::vector<std::string>{baseCfg.modelType}
                                   : batch.modelTypes;
    std::vector<int> phases      = batch.phases.empty()
                                   ? std::vector<int>{baseCfg.phase}
                                   : batch.phases;

    // When use_dynain=true and both phase 1 and 2 are in the list,
    // auto-compute the phase 1 dynain filename to inject into phase 2.
    bool autoChain = baseCfg.useDynain
                     && (std::find(phases.begin(), phases.end(), 1) != phases.end())
                     && (std::find(phases.begin(), phases.end(), 2) != phases.end());
    // ★모델 종류가 둘 이상이면 종류를 이름에 넣는다(2026-11-07 · 사용자 결정) — 예전엔 이름에 종류가 없어 [stacked, wound] 가
    //   같은 덱에 차례로 썼다(앞 커밋부터는 거절). 하나뿐이면 문서의 예전 이름 그대로
    const bool typeInName = std::set<std::string>(mts.begin(), mts.end()).size() >= 2;

    std::vector<BatteryConfig> combos;
    std::vector<bool> chainHead;   // 자동 사슬의 첫 phase — dynain 을 받지 않는 것이 맞다(경고하지 않는다)
    for (const auto& mt : mts) {
        for (double tier : tiers) {
            bool swelled = false;   // 이 사슬의 앞 판이 열팽창으로 부풀렸다
            for (size_t pi = 0; pi < phases.size(); ++pi) {
                int ph = phases[pi];
                BatteryConfig cur = baseCfg;
                cur.modelType = mt;
                cur.tier      = tier;
                cur.phase     = ph;
                cur.nameWithModelType = typeInName;

                // Per-phase mode override (phase_modes: [swell, dent])
                // ★phase_modes 가 정한 판은 고정구를 그 판의 mode 와 사용자가 적은 값에서 다시 셈한다(2026-11-22 · 3차 6판 · 사용자 결정).
                //   swell · bare 판은 압입자 · 바닥판만 빼고 탭 · PCM 은 둔다 — phase 1 의 셀 · 탭 · PCM 번호가 phase 2 와 같다(사슬).
                //   단독 mode: swell · bare 는 설정을 읽을 때 셋 다 뺀다(그대로). 예전엔 기본 mode 로 정한 값을 물려받아 권취 swell 판이
                //   경계 없는 압입자 · 바닥판을 싣고, 기본 mode 가 swell 이면 dent 판도 압입자 · 처방 운동 없이 썼다(rc 0)
                if (pi < batch.phaseModes.size()) {
                    cur.mode       = batch.phaseModes[pi];
                    cur.noFixture  = baseCfg.userNoFixture;
                    cur.noPcm      = baseCfg.userNoPcm || cur.noFixture;
                    cur.noImpactor = baseCfg.userNoImpactor || cur.noFixture || cur.mode == "bare" || cur.mode == "swell";
                }

                // Enable swelling for phase 2 or swell mode — swelling.enabled 를 적었으면 그 값 그대로(2026-12-03)
                if (!cur.swelling.enabledSet) cur.swelling.enabled = (ph == 2 || cur.mode == "swell");

                // Auto-chain: later phases get *INCLUDE_DYNAIN from the previous phase output
                if (autoChain && pi > 0 && cur.dynainFile.empty()) {
                    int prevPhase = phases[pi - 1];
                    // ★*INCLUDE_DYNAIN 은 산출 덱 옆에서 솔버가 찾을 이름이다(§43.1 · 2026-11-07) — 앞 phase 덱과 같은 폴더라 접두사의
                    //   파일 이름 부분만 쓴다. 예전엔 YAML 폴더로 푼 접두사를 통째로 붙여 `battery cfg/b.yaml` 의 phase 2 덱이
                    //   cfg/bt_tier0_phase1.dynain(덱 폴더 기준이면 cfg/cfg/…)을, 절대 경로 설정이면 그 절대 경로를 적었다
                    const size_t cut = cur.output.find_last_of("/\\");
                    cur.dynainFile = (cut == std::string::npos ? cur.output : cur.output.substr(cut + 1))
                                   + (typeInName ? "_" + mt : std::string())   // 앞 phase 덱 이름과 같은 규칙
                                   + batteryTierSuffix(tier)
                                   + "_phase" + std::to_string(prevPhase)
                                   + ".dynain";
                    cur.swellHeld = swelled;   // 앞 판의 dynain 이 이미 부푼 모양 · 응력이다 — 온도를 다시 올리면 두 번 부푼다
                }
                swelled = swelled || batterySwellsByTemperature(cur);

                combos.push_back(cur);
                chainHead.push_back(autoChain && pi == 0);
            }
        }
    }

    auto label = [](const BatteryConfig& c) {
        char tierBuf[32];
        snprintf(tierBuf, sizeof(tierBuf), "%g", c.tier);
        return "model_type " + c.modelType + " · tier " + tierBuf + " · phase " + std::to_string(c.phase);
    };
    std::map<std::string, std::vector<std::string>> byName;   // 파일 이름 → 그 이름을 쓸 조합
    for (const auto& c : combos) byName[batteryKFilePath(c)].push_back(label(c));
    bool clash = false;
    for (const auto& [name, who] : byName) {
        if (who.size() < 2) continue;
        if (!clash) console.error("[battery] batch 의 두 조합이 같은 파일 이름에 쓴다 — 하나가 다른 하나를 덮는다(아무 파일도 쓰지 않았다)");
        clash = true;
        std::string list;
        for (const auto& w : who) list += (list.empty() ? "" : " / ") + w;
        console.error("[battery]   " + name + " ← " + list);
    }
    if (clash) {
        console.info("[battery] 이름은 <output><tier>_phase{1|2}.k 다(모델 종류가 둘 이상이면 <output>_<model_type><tier>_phase{1|2}.k · "
                     "tier 는 _tier-1 · _tier0 · _tier0_5 · _tier1 · _tier2 · phase 2 가 아니면 _phase1) — 겹치는 조합은 output 을 달리 해 "
                     "따로 돌려라");
        return 1;
    }
    // ★쓸 덱 전부를 읽는 파일(명령줄의 설정 YAML)과 견준다 — 하나라도 쓰기 전에(2026-11-08 · 6차 검토 G6). 예전엔 견주지 않아 덱
    //   자리가 설정을 가리키는 심볼릭 링크면 rc 0 으로 설정을 덮었다
    {
        std::vector<std::string> decks;
        for (const auto& [name, who] : byName) { (void)who; decks.push_back(name); }
        std::vector<KooRemapper::output_guard::Input> dynains;
        for (const auto& c : combos) dynains.push_back({batteryDynainPath(c, KooRemapper::deckscan::dirOf(c.output)), "dynain"});
        if (KooRemapper::output_guard::refuse("battery", decks, dynains, console)) return 1;
    }
    // ★조합 하나라도 못 만들면 rc 1 과 못 만든 조합의 요약(2026-11-07) — 예전엔 실패를 버리고 rc 0 이었다(자동화는 rc 만 본다).
    //   나머지 조합은 끝까지 만든다
    std::vector<std::string> failed;
    for (size_t ci = 0; ci < combos.size(); ++ci) {
        const auto& c = combos[ci];
        if (generateBatteryKFile(c, console).empty()) {
            failed.push_back(label(c) + " → " + batteryKFilePath(c));
            continue;
        }
        // ★dynain 을 바란 조합이 그것을 받지 못하면 알린다(2026-11-08) — 예전엔 말없이 *INCLUDE_DYNAIN 이 빠졌다
        const std::string warn = chainHead[ci] ? std::string() : batteryDynainSkipWarning(c);
        if (!warn.empty()) console.warning(warn);
    }
    if (!failed.empty()) {
        console.error("[battery] batch 의 조합 " + std::to_string(combos.size()) + "개 가운데 " + std::to_string(failed.size()) +
                      "개를 만들지 못했다(까닭은 위 [ERROR] 다)");
        for (const auto& f : failed) console.error("[battery]   " + f);
        return 1;
    }
    return 0;
}

// ─────────────────────────────────────────────────────────────
// runBattery entry point
// ─────────────────────────────────────────────────────────────

int runBattery(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("battery", tabLine));
            return 1;
        }
    }
    BatteryConfig cfg;
    try {
        cfg = parseBatteryConfig(yamlFile);
    } catch (const KooRemapper::YamlNumberError& e) {
        console.error(std::string("[battery] ") + e.what());   // 수 칸(Q3 · U4) — 다른 단독 op 과 같은 꼴 「[<op>] <키> 를 수로 읽지 못했다」
        return 1;
    } catch (const std::exception& e) {
        console.error(e.what());
        return 1;
    }
    for (const auto& w : cfg.warnings) console.warning(w);   // D12 — 모르는 키(rc 그대로)

    // YAML 안의 상대 경로 = 그 YAML 폴더 기준 (§3.1(a), 다른 op 과 같은 규칙).
    // 예전엔 battery 만 작업 폴더 기준이라 'battery cfg/bat.yaml' 이 산출 덱을 작업 폴더에 떨궜다.
    {
        std::string configDir;
        size_t lastSlash = yamlFile.find_last_of("/\\");
        if (lastSlash != std::string::npos) configDir = yamlFile.substr(0, lastSlash);
        cfg.output     = KooRemapper::yamlResolvePath(configDir, cfg.output);
        // dynain_file 은 경로 해석 대상이 아니다 — *INCLUDE_DYNAIN 다음 줄에 적힌 문자열을
        // 그대로 찍는다. 솔버는 그 줄을 덱이 있는 폴더 기준으로 읽으므로 configDir 을 붙이면
        // include 가 어긋난다(batteryDynainOverlapWarnings 도 덱의 폴더에서 찾는다).
    }

    // Batch mode?
    bool isBatch = !cfg.batch.tiers.empty() ||
                   !cfg.batch.phases.empty() ||
                   !cfg.batch.modelTypes.empty();

    if (isBatch) {
        if (generateBatch(cfg, console) != 0) return 1;
    } else {
        // ★덱을 쓰기 전에 읽는 파일(명령줄의 설정 YAML)과 견준다(2026-11-08 · 6차 검토 G6 — 예전엔 링크로 설정을 덮고 rc 0)
        if (KooRemapper::output_guard::refuse("battery", {batteryKFilePath(cfg)}, {{batteryDynainPath(cfg, KooRemapper::deckscan::dirOf(cfg.output)), "dynain"}}, console)) return 1;
        std::string out = generateBatteryKFile(cfg, console);
        if (out.empty()) return 1;
        // ★use_dynain: true 인데 dynain_file 이 비면 *INCLUDE_DYNAIN 이 빠진다 — 알린다(2026-11-08 · 예전엔 말없이)
        const std::string warn = batteryDynainSkipWarning(cfg);
        if (!warn.empty()) console.warning(warn);
    }

    return 0;
}
