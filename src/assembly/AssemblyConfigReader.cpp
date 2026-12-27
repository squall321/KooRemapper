#include "assembly/AssemblyConfigReader.h"
#include "util/ContactKeywords.h"  // skip_existing 의 낱말
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "validation/MaterialCardValidator.h"
#include <fstream>
#include <sstream>
#include <map>
#include <stdexcept>
#include <algorithm>
#include <cerrno>
#include <climits>
#include <cmath>
#include <cstdlib>
#include <optional>
#include <set>
#include <iostream>

// Knowledge graph (lat.md):
//   @lat: [[modules/assembly]]

namespace KooRemapper {

std::string AssemblyConfigReader::trim(const std::string& str) {
    size_t start = 0;
    size_t end = str.length();
    while (start < end && std::isspace(str[start])) start++;
    while (end > start && std::isspace(str[end - 1])) end--;
    return str.substr(start, end - start);
}

// 값 뒤 인라인 주석 제거 — 명령 공용 규칙(따옴표 안·공백 없이 붙은 # 은 값)을 쓴다
static std::string stripComment(const std::string& str) {
    return KooRemapper::yamlStripComment(str);
}

static int countIndent(const std::string& line) {
    int n = 0;
    while (n < static_cast<int>(line.length()) && line[n] == ' ') n++;
    return n;
}

// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
static std::string stripQuotes(const std::string& s) {
    return yamlDecodeQuotedScalar(s);
}

// 숫자 하나를 끝까지 읽는다 — 못 읽으면 false(조용히 버리지 않는다 · 단독 contact 의 규칙과 같다)
static bool caParseNum(const std::string& v, double& out) {
    if (v.empty()) return false;
    char* end = nullptr;
    out = std::strtod(v.c_str(), &end);
    return end && *end == '\0' && std::isfinite(out);
}
static bool caParseInt(const std::string& v, int& out) {
    if (v.empty()) return false;
    char* end = nullptr;
    errno = 0;
    const long l = std::strtol(v.c_str(), &end, 10);
    if (!end || *end != '\0' || errno == ERANGE || l < INT_MIN || l > INT_MAX) return false;
    out = static_cast<int>(l);
    return true;
}

// PID 목록: "[1, 2, 3]" 또는 "1 2 3" / "1,2,3" — 칸마다 정수 전체(사용자 결정 Q3 · 예전엔 `ss >> pid` 가 못 읽는 칸에서 말없이 멈춰
//   「[1, 2a, 3]」 이 [1, 2] 였다)
static std::vector<int> parsePidList(const std::string& raw, const std::string& key) {
    std::string s = stripComment(raw);
    for (auto& c : s) if (c == '[' || c == ']' || c == ',') c = ' ';
    std::istringstream ss(s);
    std::vector<int> out;
    std::string tok;
    while (ss >> tok) out.push_back(yamlInt(key, tok));
    return out;
}

// op 형마다 파트 번호를 담는 자리 — single(0 = 모두 · -1 = 목록을 보라)과 list(적은 차례). 목록만 드는 형은 single 이 없고(빈 목록 = 모두),
// 파트로 고르지 않는 형은 둘 다 없다
struct PidSlots { int* single = nullptr; std::vector<int>* list = nullptr; };
static PidSlots pidSlots(AssemblyOperation& op) {
    switch (op.type) {
        case AssemblyOperation::REPLACE:         return {&op.replace.targetPid, &op.replace.targetPids};
        case AssemblyOperation::SQUEEZE:         return {&op.squeeze.targetPid, &op.squeeze.targetPids};
        case AssemblyOperation::RESTACK:         return {&op.restack.targetPid, &op.restack.targetPids};
        case AssemblyOperation::BEND:            return {&op.bend.targetPid, &op.bend.targetPids};
        case AssemblyOperation::INDENT:          return {&op.indent.targetPid, &op.indent.targetPids};
        case AssemblyOperation::FORMSTRAIN:      return {&op.formstrain.targetPid, &op.formstrain.targetPids};
        case AssemblyOperation::TET10_CONVERT:   return {&op.tet10.targetPid, &op.tet10.targetPids};
        case AssemblyOperation::REFINE:          return {&op.refine.targetPid, &op.refine.targetPids};
        case AssemblyOperation::ELFORM:          return {&op.elform.targetPid, &op.elform.targetPids};
        case AssemblyOperation::DISCONNECT:      return {&op.disconnect.targetPid, &op.disconnect.targetPids};
        case AssemblyOperation::IGA:             return {&op.iga.targetPid, &op.iga.targetPids};
        case AssemblyOperation::WARPAGE:         return {&op.warpage.targetPid, &op.warpage.targetPids};
        case AssemblyOperation::OFFSET:          return {&op.offset.sourcePid, &op.offset.sourcePids};
        case AssemblyOperation::FILLET:          return {&op.fillet.targetPid, &op.fillet.targetPids};
        case AssemblyOperation::SPLIT:           return {&op.split.targetPid, &op.split.targetPids};
        case AssemblyOperation::EXTRACT_SURFACE: return {&op.extractSurface.targetPid, &op.extractSurface.targetPids};
        case AssemblyOperation::WRAP:            return {nullptr, &op.wrap.targetPids};          // 층 차례(안 → 밖) 그대로
        case AssemblyOperation::MERGE:           return {nullptr, &op.merge.pids};
        case AssemblyOperation::MATSWAP:         return {nullptr, &op.matswap.pids};
        case AssemblyOperation::MATDB:           return {nullptr, &op.matdb.targetPids};
        case AssemblyOperation::CNRB2SOLID:      return {nullptr, &op.cnrb2solid.targetPids};
        case AssemblyOperation::HFDAMP:          return {nullptr, &op.hfdamp.targetPids};
        default:                                 return {};
    }
}

std::vector<int> AssemblyConfigReader::pidsOf(const AssemblyOperation& op) {
    const PidSlots at = pidSlots(const_cast<AssemblyOperation&>(op));   // 읽기만 한다
    if (at.single && *at.single != -1) return {*at.single};
    return at.list ? *at.list : std::vector<int>{};
}

// operations[] 항목의 target_pid · target_pids · pids · pid 값을 그 형의 자리(pidSlots)에 넣는다 — 값 규칙(all · N · N-M · [목록])은 단독 명령과
// 같은 함수(parsePidValue). 한 줄 값과 블록 목록(값이 빈 키 아래 「- N」 줄 — 항목마다 [N] 으로 · 2026-12-03)이 같이 쓴다.
// ★예전엔 형마다 줄이 하나씩이라 빠진 형은 말없이 버렸고(matdb · hfdamp 는 파트 하나를 적어도 덱 전체 · rc 0), 목록 자리가 없는 형은 마지막
//   번호만 남았다(2026-12-22)
static void readOpPidValue(AssemblyOperation& op, const std::string& val) {
    const PidSlots at = pidSlots(op);
    if (!at.list) return;   // 파트로 고르지 않는 형 — 부르는 쪽이 먼저 거절한다(refuseTargetPid)
    auto& list = *at.list;
    AssemblyConfigReader::parsePidValue(val,
        [&](int pid) {
            if (at.single) { *at.single = pid; return; }
            if (pid == 0 && op.type == AssemblyOperation::MATSWAP) op.matswap.swapAll = true;   // all — matswap 은 빈 목록이 「모두」 가 아니다
            if (pid == 0) list.clear();   // all
            else if (pid != -1) list.assign(1, pid);   // -1 은 목록 표지(음수는 값 함수가 거른다)
        },
        [&](int pid) { list.push_back(pid); });
}

// 파트로 고르지 않는 단계(pidSlots 에 자리가 없는 형 — 새 형도 저절로 든다)에 target_pid(s) 를 적었을 때 할 일 — 제 파트 칸이 있는 단계는 그 칸 이름
// (2026-12-22 · 사용자 결정 「멈추고 말한다」 — 예전엔 말없이 버려 load · contact 이 엉뚱한 파트에, control · strip 이 덱 전체에 걸렸다 · rc 0)
static const char* ownPartKey(AssemblyOperation::Type type) {
    switch (type) {
        case AssemblyOperation::LOAD:     return "대상 파트는 loads[] 항목의 part 에 적는다";
        case AssemblyOperation::BOUNDARY: return "대상 파트는 boundaries[] 항목의 part 에 적는다";
        case AssemblyOperation::RBE:      return "대상 파트는 constraints[] · rbe[] 항목의 part 에 적는다";
        case AssemblyOperation::CONTACT:  return "두 쪽 파트는 contacts[] 항목의 slave · master 에 pid · pids 로 적는다";
        case AssemblyOperation::GENERATE: return "만들 파트의 번호는 pid 에 적는다";
        default:                          return "파트를 고르지 않는 단계다. 그 줄을 지우십시오";
    }
}

std::vector<AssemblyOperation> AssemblyConfigReader::perPart(const AssemblyOperation& op) {
    switch (op.type) {
        case AssemblyOperation::REPLACE:
        case AssemblyOperation::SQUEEZE:
        case AssemblyOperation::RESTACK:
        case AssemblyOperation::INDENT:
        case AssemblyOperation::DISCONNECT:
        case AssemblyOperation::EXTRACT_SURFACE:
        case AssemblyOperation::OFFSET:
        case AssemblyOperation::FORMSTRAIN:
        case AssemblyOperation::REFINE:
        case AssemblyOperation::SPLIT:
            break;
        default: return {op};
    }
    AssemblyOperation base = op;
    const std::vector<int> given = *pidSlots(base).list;
    if (given.empty()) return {op};
    std::vector<int> pids;
    for (int pid : given) {
        if (std::find(pids.begin(), pids.end(), pid) == pids.end()) pids.push_back(pid);
    }
    pidSlots(base).list->clear();
    std::vector<AssemblyOperation> out;
    for (size_t k = 0; k < pids.size(); ++k) {
        *pidSlots(base).single = pids[k];
        base.partNote = "PID " + std::to_string(pids[k]) + "(목록 " + std::to_string(k + 1) + "/" + std::to_string(pids.size()) + ")";
        out.push_back(base);
    }
    return out;
}

AssemblyConfig AssemblyConfigReader::readFile(const std::string& filename) {
    std::ifstream file(filename);
    if (!file.is_open()) {
        throw std::runtime_error("Cannot open assembly config: " + filename);
    }
    std::stringstream buffer;
    buffer << file.rdbuf();
    return readString(buffer.str());
}

// ★읽다 멈춰도(값 · 필수 키 오류) 그때까지 모은 모르는 키 경고를 남긴다(2026-12-04 · 리뷰) — `sorce:` 오타가 「source 가 없다」 로 멈추면
//   그 오타를 알리는 D12 경고가 config 와 함께 버려졌다. 부르는 쪽이 lastWarnings() 를 오류보다 먼저 낸다
AssemblyConfig AssemblyConfigReader::readString(const std::string& yamlContent) {
    AssemblyConfig config;
    lastWarnings_.clear();
    try {
        readInto(yamlContent, config);
    } catch (...) {
        lastWarnings_ = config.warnings;
        throw;
    }
    lastWarnings_ = config.warnings;
    return config;
}

void AssemblyConfigReader::readInto(const std::string& yamlContent, AssemblyConfig& config) {
    // ★모르는 키는 경고 한 줄 — rc 는 그대로(2026-12-03 D12 사용자 결정). 예전엔 맨 위 · material · operations[] 항목 · 하위 목록의 모르는 키를
    //   말없이 건너뛰었다(`frction: 0.2` 는 기본 마찰로 돌았다). 경고는 config.warnings 에 모아 runAssemble 이 낸다.
    //   operations[] 항목은 형마다 키 표를 따로 두지 않는다 — 이 파일이 견주는 키 글자 전부(어느 형에도 없는 키만 알린다 · 그 형이 안
    //   쓰는 다른 형의 키는 알리지 못한다). 하위 목록(contacts · loads · boundaries · constraints · materials 규칙 · layers · targets ·
    //   data_bbox)은 그 목록의 키 표로 본다
    KooRemapper::YamlKeyGuard topGuard("assemble", {"base_model", "output", "dynamic_relaxation", "dynain_embed", "flatten_includes",
                                                    "strict_no_write", "operations", "material"});
    KooRemapper::YamlKeyGuard materialGuard("assemble", {"E", "nu"});
    KooRemapper::YamlKeyGuard opGuard("assemble", {
        "base_model", "output", "dynamic_relaxation", "dynain_embed", "flatten_includes", "strict_no_write",
        "operations", "material", "target_pid", "target_pids", "target_name", "exclude_name", "element_size",
        "element_size_r", "element_size_s", "element_size_t", "offset", "bbox_scale", "bbox_scale_r", "bbox_scale_s",
        "bbox_scale_t", "ir", "styp", "tollg", "pr", "ps", "pt", "nisr", "niss", "nist", "thickness", "num_elements",
        "nz", "element_type", "title", "name", "pid", "czm_normal", "czm_shear", "material_card", "match",
        "match_part", "mid", "mat_type", "thermal", "pids", "as_segment", "facing", "slave", "master", "action",
        "type", "contact_type", "friction", "title_prefix", "scope", "tolerance", "normal_angle", "auto_create",
        "skip_existing", "subtract_existing", "include", "exclude", "option", "nfls", "sfls", "param", "eraten",
        "erates", "ct2cn", "k", "frad", "h0", "lmin", "lmax", "ftosa", "chlm", "bc_flag", "bc_flg", "algo", "part",
        "mode", "value", "select", "curve", "direction", "angle", "set_id", "contact_id", "dof", "dofx", "dofy",
        "dofz", "dofrx", "dofry", "dofrz", "x_min", "x_max", "y_min", "y_max", "pid_refs", "source_pid", "plane",
        "source", "dat_file", "dat_top", "dat_bottom", "expression", "detail_flat", "shell_bent", "simple_bent",
        "prestress", "flip_input_x", "flip_input_y", "flip_input_z", "flip_x", "flip_y", "flip_z", "eps_x", "eps_y",
        "eps_z", "interface_contact", "drop_height", "pid_start", "layers", "depth", "r1", "r2", "bottom_ratio",
        "stress", "shell_thickness", "shape", "points", "min_curvature", "elform", "ratio", "target_elform",
        "cohesive_part_id", "failure_strain", "face", "output_pid", "mid_surface", "midsurface", "targets", "scan_element_size", "scan_offset",
        "deflection_axis", "unit", "mask_value", "noise_threshold", "morph_factor", "finite_strain",
        "outside_behavior", "debug", "debug_prefix", "data_bbox", "offset_direction", "thickness_formula",
        "num_layers", "use_local_normals", "bbox_xmin", "bbox_xmax", "bbox_ymin", "bbox_ymax", "bbox_zmin",
        "bbox_zmax", "node_id_min", "node_id_max", "element_id_min", "element_id_max", "connection_mode",
        "czm_part_id", "czm_mid", "prestress_mode", "inner_offset", "outer_offset", "new_pid", "new_secid",
        "new_mid", "part_title", "shell_offset", "czm_material_card", "material_cards", "bundle", "mids", "swap_all",
        "loads", "contacts", "actions", "boundaries", "constraints", "rbe", "axis", "tension", "center", "dynain",
        "lx", "ly", "lz", "nx", "ny", "rho", "E", "nu", "secid", "endtime", "tssfac", "dt2ms", "hgen", "rwen",
        "slnten", "rylen", "ihq", "qh", "q1", "q2", "bulk_type", "energy", "preset", "dt", "dt_plot", "dt_thdt",
        "dt_dump", "extent", "neiph", "radius", "faces", "angle_min", "angle_max", "fix_jacobian", "smooth_iter", "database",
        "damping_alpha_scale", "damping_alpha_floor", "damping_apply_to_all_parts", "damping_target_freq_hz",
        "damping_freq_hz", "damping_preset", "materials", "PR", "RHO", "radius_scale", "num_circum_nodes",
        "inner_radius_ratio", "axis_direction", "z_tolerance", "r_tolerance", "head_offset_r", "head_thickness",
        "head_position", "dt_target", "cdamp", "fhigh_ratio", "divisions", "method", "tol", "keywords", "config",
        "node_id_offset", "elem_id_offset", "use_include"});
    KooRemapper::YamlKeyGuard igaTargetGuard("assemble", {"target_pid", "target_pids", "target_name", "exclude_name", "element_size",
        "element_size_r", "element_size_s", "element_size_t", "offset", "bbox_scale", "bbox_scale_r", "bbox_scale_s", "bbox_scale_t",
        "ir", "styp", "tollg", "pr", "ps", "pt", "nisr", "niss", "nist"});
    KooRemapper::YamlKeyGuard layerGuard("assemble", {"thickness", "num_elements", "nz", "element_type", "title", "name", "pid",
        "czm_normal", "czm_shear", "material_card"});
    KooRemapper::YamlKeyGuard matdbRuleGuard("assemble", {"match", "match_part", "mid", "mat_type", "thermal"});
    KooRemapper::YamlKeyGuard contactGuard("assemble", {"pid", "pids", "as_segment", "facing", "slave", "master", "action", "type",
        "contact_type", "friction", "title", "title_prefix", "scope", "tolerance", "normal_angle", "auto_create", "skip_existing",
        "subtract_existing", "include", "exclude", "option", "nfls", "sfls", "param", "eraten", "erates", "ct2cn", "k", "frad", "h0",
        "lmin", "lmax", "ftosa", "chlm", "bc_flag", "bc_flg", "algo"});
    KooRemapper::YamlKeyGuard loadGuard("assemble", {"part", "mode", "value", "select", "curve", "direction", "angle", "set_id",
        "contact_id"});
    KooRemapper::YamlKeyGuard boundaryGuard("assemble", {"part", "dof", "select", "angle", "set_id", "dofx", "dofy", "dofz",
        "dofrx", "dofry", "dofrz", "direction"});
    KooRemapper::YamlKeyGuard rbeGuard("assemble", {"part", "select", "type", "mode", "angle", "direction"});
    KooRemapper::YamlKeyGuard dataBboxGuard("assemble", {"x_min", "x_max", "y_min", "y_max"});
    auto warnKey = [&](KooRemapper::YamlKeyGuard& g, const std::string& key, const std::string& where) {
        if (auto m = g.check(key, where); !m.empty()) config.warnings.push_back(m);
    };

    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::istringstream tabStream(yamlContent);
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(tabStream, tabLine))
            throw std::runtime_error(KooRemapper::yamlTabIndentMessage("assemble", tabLine));
    }

    // Collect all lines first (needed for multi-line block lookahead)
    // ★논리 줄로 모은다(2026-12-04 · YamlLogicalLines.h) — 여러 줄 흐름 목록 · 접힌 평문 · 접힌 따옴표를 한 줄로 잇고, 카드 키가 아닌
    //   블록 스칼라('notes: |')는 한 줄 따옴표 값으로 바꾼다(내용 줄을 키로 읽지 않는다). 카드 블록은 줄째 그대로 — 아래 카드 규칙이 읽는다.
    //   이을 수 없는 꼴 · 경로 · 제목 키의 제어 문자는 여기서 rc 1(탭 검사와 같은 자리)
    std::vector<std::string> lines;
    {
        std::vector<std::string> raw;
        std::istringstream stream(yamlContent);
        std::string line;
        while (std::getline(stream, line)) {
            if (!line.empty() && line.back() == '\r') line.pop_back();
            raw.push_back(line);
        }
        // 윈도우 편집기가 붙인 BOM 이 첫 키('base_model')를 망가뜨려 'base_model not specified' 였다
        if (!raw.empty()) KooRemapper::yamlStripBOM(raw[0]);
        std::vector<int> lineOf;
        std::string why;
        // 한 줄 목록만 읽는 칸의 여러 줄 꼴도 한 줄로 접어 받는다(2026-12-23 — 예전엔 strip 의 keywords 는 rc 1, fillet 의 faces 는 말없이 모든 면이었다)
        static const std::vector<std::string> kFold = {"keywords", "faces", "pids", "mids", "center", "direction", "include", "exclude", "targets/target_pids", "scan_element_size", "scan_offset"};
        if (!KooRemapper::yamlLogicalLines(raw, lines, lineOf, why, KooRemapper::yamlCardBlockKeys(), true, kFold))
            throw std::runtime_error(KooRemapper::yamlTabIndentMessage("assemble", why));
    }

    enum class Section { NONE, OPERATIONS, MATERIAL };
    Section section = Section::NONE;
    bool inOperationItem = false;
    bool inLayersList = false;
    bool inLayerItem = false;
    int layersKeyIndent = 0;   // indent of "layers:" key, used to guard layer item detection
    bool inTargetsList = false;
    bool inTargetItem = false;
    int targetsKeyIndent = 0;  // indent of "targets:" key for IGA
    bool inDataBboxSection = false;
    int dataBboxIndent = 0;    // indent of "data_bbox:" key for warpage
    bool readingMaterialCard = false;
    bool readingCzmMaterialCard = false;
    int materialCardBaseIndent = 0;
    int materialCardKeyIndent = 0;   // 블록을 연 키의 열 — 얕은 내용 줄을 가려내는 기준
    enum class MaterialCardTarget { NONE, RESTACK_LAYER, OFFSET, OFFSET_CZM, OFFSET_MULTI };
    MaterialCardTarget materialCardTarget = MaterialCardTarget::NONE;
    bool inShapeSection = false;
    bool inPointsList = false;
    int pointsKeyIndent = 0;   // indent of "points:" key for indent shape
    bool inMaterialCardsList = false;
    int materialCardsKeyIndent = 0;
    std::vector<size_t> materialCardsOps;  // material_cards 키를 쓴 offset op — 카드가 0개면 끝에서 오류

    bool readingMaterialCardsItem = false;
    bool inMatdbRulesList = false;
    bool inMatdbRuleItem = false;
    int matdbRulesKeyIndent = 0;
    bool inLoadCasesList = false;
    bool inLoadCaseItem = false;
    int loadCasesKeyIndent = 0;
    bool inLoadCurveList = false;
    int loadCurveKeyIndent = 0;
    bool inContactActionsList = false;
    std::vector<int>* contactPidList = nullptr;   // slave/master 밑 `pids:` 블록 목록이 열려 있으면 그 자리
    bool inContactActionItem = false;
    int contactActionsKeyIndent = 0;
    bool inContactSlave = false;
    bool inContactMaster = false;
    bool inBoundaryList = false;
    bool inBoundaryItem = false;
    int boundaryListKeyIndent = 0;
    bool inRbeList = false;
    bool inRbeItem = false;
    int rbeListKeyIndent = 0;
    int pendingOpDashIndent = -1;   // '-' 만 있는 줄의 열 — 앞단이 합치지 못한 것(빈 항목 · 목록 속 목록)
    int opPidBlockIndent = -1;      // 값이 빈 target_pid(s) 키의 열 — 그 아래 「- N」 줄이 블록 목록이다(2026-12-03)
    std::string opPidBlockKey;      // 그 키 이름(오류 글에 쓴다)
    int opPidBlockItems = 0;
    // 값도 항목도 없는 파트 키 — 경고 한 줄(단독 명령의 PidBlock 과 같은 글 · 2026-12-22 · 예전엔 말없이 안 준 것이었다). matdb · hfdamp 는 rc 1 —
    //   파트를 고르려다 덱 전체의 재질 · 감쇠를 바꾸지 않게
    auto closePidBlock = [&]() {
        if (opPidBlockIndent >= 0 && opPidBlockItems == 0 && !config.operations.empty()) {
            const std::string m = "Operation " + std::to_string(config.operations.size()) + ": " + opPidBlockKey +
                                  " 값이 비었다 — [1, 3] 처럼 한 줄에 적거나 「- N」 줄로 적어라";
            const auto t = config.operations.back().type;
            if (t == AssemblyOperation::MATDB || t == AssemblyOperation::HFDAMP) throw std::runtime_error(m);
            config.warnings.push_back("[assemble] " + m + "(키를 안 준 것으로 본다)");
        }
        opPidBlockIndent = -1;
    };
    std::string opTypeText;   // 지금 항목의 type 글자
    auto refuseTargetPid = [&](const std::string& key, bool item = false) {   // 파트로 고르지 않는 단계의 target_pid(s) — 항목 바로 아래 · 그 단계의 하위 목록
        // 항목 바로 아래(item)는 다른 이름 pid · pids 도 같다(2026-12-23 — 예전엔 말없이 버렸다). generate 의 pid 는 만들 파트의 번호다
        const bool alias = item && (key == "pids" || (key == "pid" && config.operations.back().type != AssemblyOperation::GENERATE));
        if (key != "target_pid" && key != "target_pids" && !alias) return;
        throw std::runtime_error("Operation " + std::to_string(config.operations.size()) + " (" + opTypeText + "): 이 단계는 " + key +
                                 " 를 쓰지 않는다 — " + ownPartKey(config.operations.back().type));
    };
    std::map<size_t, std::string> opPidKeySeen;   // operations[] 항목마다 처음 본 target_pid · target_pids 키 — 둘 다면 rc 1(리뷰 8)
    std::set<std::string> topOnlyWarned;          // 항목 안에 둔 맨 위 키 — 키마다 한 번 알린다

    // 카드류 키(material_card·czm_material_card·material_cards 항목)의 값을 한 규칙으로 읽는다.
    // 예전엔 val == "|" 정확 비교라 '|-' '|+' '>' '|2' 와 따옴표 스칼라가 else 로 빠져 그 값 한 줄이
    // 그대로 *MAT 카드가 됐다 — 덱에 쓰레기 한 줄이 찍히고 *PART 의 mid 가 0 이 됐다.
    // chomping 지시자(-,+)는 머리표로 알아보되 끝 빈 줄은 어느 쪽이든 버린다(clip): *MAT 카드 뒤
    // 빈 줄은 LS-DYNA 에 뜻이 없는 반면, 같은 내용 카드를 '다른 카드' 로 만들어 MID 를 쪼갠다.
    // 카드 값 오류는 여기 담아 두고 다음 줄 처리 전에 던진다 — op 하위 키 분기가 catch(...) 로
    // 감싸여 있어 거기서 던지면 예외가 조용히 먹히고 깨진 카드가 그대로 덱이 된다.
    std::string cardError;
    std::string materialCardKeyName;   // 얕은 내용 줄 메시지에 쓸 카드 키 이름
    auto openCardBlock = [&](const YamlBlockHeader& h, MaterialCardTarget tgt, int keyCol, size_t at) {
        readingMaterialCard      = (tgt == MaterialCardTarget::RESTACK_LAYER ||
                                    tgt == MaterialCardTarget::OFFSET);
        readingCzmMaterialCard   = (tgt == MaterialCardTarget::OFFSET_CZM);
        readingMaterialCardsItem = (tgt == MaterialCardTarget::OFFSET_MULTI);
        materialCardTarget = tgt;
        materialCardKeyIndent = keyCol;
        if (h.indent > 0) {                       // 명시 들여쓰기 지시자는 부모(키 열) 기준이다
            materialCardBaseIndent = keyCol + h.indent;
            return;
        }
        materialCardBaseIndent = keyCol + 2;      // 내용 줄을 못 찾으면 예전 기본값
        for (size_t ahead = at + 1; ahead < lines.size(); ++ahead) {
            std::string aheadTrimmed = trim(lines[ahead]);
            if (aheadTrimmed.empty() || aheadTrimmed[0] == '#') continue;
            int aheadIndent = countIndent(lines[ahead]);
            if (aheadIndent <= keyCol) break;     // 블록이 비어 있다 — 그 줄은 다음 키다
            materialCardBaseIndent = aheadIndent;
            break;
        }
    };
    // 블록이 끝나는 자리에서 끝 빈 줄을 버린다(위 주석의 clip 규칙)
    auto closeCardBlock = [&]() {
        if (!config.operations.empty()) {
            auto& cop = config.operations.back();
            std::string* dst = nullptr;
            if (materialCardTarget == MaterialCardTarget::RESTACK_LAYER &&
                cop.type == AssemblyOperation::RESTACK && !cop.restack.layers.empty())
                dst = &cop.restack.layers.back().materialCard;
            else if (materialCardTarget == MaterialCardTarget::OFFSET &&
                     cop.type == AssemblyOperation::OFFSET)
                dst = &cop.offset.materialCard;
            else if (materialCardTarget == MaterialCardTarget::OFFSET_CZM &&
                     cop.type == AssemblyOperation::OFFSET)
                dst = &cop.offset.czmMaterialCard;
            else if (materialCardTarget == MaterialCardTarget::OFFSET_MULTI &&
                     cop.type == AssemblyOperation::OFFSET && !cop.offset.materialCards.empty())
                dst = &cop.offset.materialCards.back();
            if (dst) yamlChompBlock(*dst, ' ');
        }
        readingMaterialCard = false;
        readingCzmMaterialCard = false;
        readingMaterialCardsItem = false;
        materialCardTarget = MaterialCardTarget::NONE;
    };
    // 블록이면 블록 읽기를 열고 "", 따옴표 스칼라면 이스케이프를 푼 카드를 돌려준다.
    // 카드가 될 수 없는 값(빈 값, 접는 '>' 블록, 닫히지 않은 따옴표)은 여기서 rc=1 로 끊는다.
    auto readCardValue = [&](const char* keyName, const std::string& rawVal, int keyCol,
                             size_t& at, MaterialCardTarget tgt) -> std::string {
        std::string val = trim(stripComment(rawVal));
        YamlBlockHeader h = yamlParseBlockHeader(val);
        if (h.isBlock) {
            if (h.folded) { cardError = yamlFoldedCardMessage(keyName); return ""; }
            materialCardKeyName = keyName;
            openCardBlock(h, tgt, keyCol, at);
            return "";
        }
        if (val.empty()) {
            cardError = std::string(keyName) +
                ": 값이 비어 있습니다 — '|' 블록이나 따옴표 문자열로 카드를 주세요 / empty value";
            return "";
        }
        if (rawVal[0] == '"' || rawVal[0] == '\'') {
            // 플랫폼(argbuild)·pyKooCAE 가 내보내는 따옴표 카드 — PyYAML 은 긴 값을 여러 줄로 접는다
            std::string joined;
            size_t endLine = at;
            if (!yamlJoinQuotedScalar(lines, at, rawVal, joined, endLine)) {
                cardError = std::string(keyName) +
                    ": 따옴표가 닫히지 않았습니다 / unterminated quoted scalar";
                return "";
            }
            at = endLine;
            std::string card = yamlDecodeQuotedScalar(joined);
            yamlChompBlock(card, ' ');
            return card;
        }
        yamlChompBlock(val, ' ');
        return val;   // 평문 한 줄 — 카드로 쓸 수 있는지는 validateOperation 이 본다
    };

    // 지금 읽고 있는 카드 문자열 — 블록 안 빈 줄이 *MAT_..._TITLE 의 제목 자리인지 볼 때 쓴다
    auto currentCard = [&]() -> std::string* {
        if (config.operations.empty()) return nullptr;
        auto& op = config.operations.back();
        switch (materialCardTarget) {
            case MaterialCardTarget::RESTACK_LAYER:
                if (op.type == AssemblyOperation::RESTACK && !op.restack.layers.empty())
                    return &op.restack.layers.back().materialCard;
                return nullptr;
            case MaterialCardTarget::OFFSET:
                if (op.type == AssemblyOperation::OFFSET) return &op.offset.materialCard;
                return nullptr;
            case MaterialCardTarget::OFFSET_CZM:
                if (op.type == AssemblyOperation::OFFSET) return &op.offset.czmMaterialCard;
                return nullptr;
            case MaterialCardTarget::OFFSET_MULTI:
                if (op.type == AssemblyOperation::OFFSET && !op.offset.materialCards.empty())
                    return &op.offset.materialCards.back();
                return nullptr;
            default:
                return nullptr;
        }
    };

    for (size_t li = 0; li < lines.size(); ++li) {
        if (!cardError.empty()) throw std::runtime_error(cardError);
        const std::string& line = lines[li];
        std::string trimmed = trim(line);
        int indent = countIndent(line);
        int keyCol = indent;   // 목록 항목 첫 줄('- key: v')이면 대시 다음이 키 열이다

        // Multi-line material_card block reading
        if (readingMaterialCard || readingCzmMaterialCard || readingMaterialCardsItem) {
            YamlBlockLineKind kind = yamlClassifyBlockLine(trimmed, indent, materialCardKeyIndent,
                                                           materialCardBaseIndent);
            // 카드 안 빈 줄은 버린다 — 남기면 LS-DYNA 가 칸이 모두 0 인 데이터 카드로 읽는다.
            // 예외는 *MAT_..._TITLE 의 제목 줄 자리다(빈 제목도 합법). 그 한 줄을 버리면
            // 데이터 줄이 한 줄 밀려 읽혀 MID 칸을 잘못 잡는다. 단독 경로도 같은 규칙이다.
            if (kind == YamlBlockLineKind::BLANK) {
                if (std::string* card = currentCard()) {
                    if (yamlCardBlankIsTitleSlot(*card)) *card += "\n";
                }
                continue;
            }
            if (kind == YamlBlockLineKind::TOO_SHALLOW) {
                cardError = yamlShallowBlockMessage(
                    materialCardKeyName.empty() ? "material_card" : materialCardKeyName,
                    indent, materialCardBaseIndent);
                continue;   // 다음 줄 처리 전에 던진다(위 주석 참고)
            }
            if (kind == YamlBlockLineKind::CONTENT) {
                // Part of the multi-line block - strip the block indentation
                std::string content = line.substr(materialCardBaseIndent);
                // Trim trailing spaces
                size_t end = content.find_last_not_of(" \t\r");
                if (end != std::string::npos) content = content.substr(0, end + 1);

                if (!config.operations.empty()) {
                    if (materialCardTarget == MaterialCardTarget::RESTACK_LAYER &&
                        config.operations.back().type == AssemblyOperation::RESTACK &&
                        !config.operations.back().restack.layers.empty()) {
                        auto& card = config.operations.back().restack.layers.back().materialCard;
                        if (!card.empty()) card += "\n";
                        card += content;
                    } else if (materialCardTarget == MaterialCardTarget::OFFSET &&
                               config.operations.back().type == AssemblyOperation::OFFSET) {
                        auto& card = config.operations.back().offset.materialCard;
                        if (!card.empty()) card += "\n";
                        card += content;
                    } else if (materialCardTarget == MaterialCardTarget::OFFSET_CZM &&
                               config.operations.back().type == AssemblyOperation::OFFSET) {
                        auto& card = config.operations.back().offset.czmMaterialCard;
                        if (!card.empty()) card += "\n";
                        card += content;
                    } else if (materialCardTarget == MaterialCardTarget::OFFSET_MULTI &&
                               config.operations.back().type == AssemblyOperation::OFFSET &&
                               !config.operations.back().offset.materialCards.empty()) {
                        auto& card = config.operations.back().offset.materialCards.back();
                        if (!card.empty()) card += "\n";
                        card += content;
                    }
                }
                continue;
            }
            // Indentation decreased → end of block
            closeCardBlock();
            // Fall through to process this line normally
        }

        if (trimmed.empty() || trimmed[0] == '#') continue;

        // ★op 항목의 target_pid(s) 블록 목록 — 값이 빈 키 아래 「- N」 줄(2026-12-03 · 사용자 결정 「모두 읽게」 · elform 카탈로그가
        //   약속한 꼴). 예전엔 이 줄을 operations 항목 첫 줄로 보아 버려 목록이 비었고(-1 · 빈 목록) 경고도 없었다. 항목마다 [N] 으로
        //   같은 값 규칙(N · N-M)에 넘긴다 — 숫자가 아닌 항목은 한 줄 목록처럼 건너뛴다. 키 열보다 얕거나 ':' 가 있는 줄에서 끝난다
        if (opPidBlockIndent >= 0) {
            if (trimmed[0] == '-' && (trimmed.size() == 1 || trimmed[1] == ' ') && indent >= opPidBlockIndent &&
                !config.operations.empty()) {
                const std::string v = stripQuotes(trim(stripComment(trimmed.substr(1))));
                if (!v.empty() && v.find(':') == std::string::npos) {
                    ++opPidBlockItems;
                    // 못 읽는 칸은 rc 1(2026-12-04 · 리뷰 6) — 예전엔 catch(...) 가 먹어 목록이 빈 채 모든 파트였다
                    try { readOpPidValue(config.operations.back(), "[" + v + "]"); }
                    catch (const std::exception& e) {
                        throw std::runtime_error("Operation " + std::to_string(config.operations.size()) + ": " + opPidBlockKey +
                                                 " 값 — " + e.what() + " — N · N-M · [N, …] · all 만 받는다");
                    }
                    continue;
                }
            }
            closePidBlock();
        }

        // 'operations:' 아래 항목 대시를 열 0 에 쓰는 것도 YAML 에서 합법이다. 예전엔 열 0 줄을 무조건
        // 최상위 키로 보고 '- type: quad8' 을 키 '- type' 으로 버려 'No operations defined' 로 끝났고,
        // 단독 명령이 안내하는 'assemble <파일>' 도 그래서 함께 실패했다.
        // 값이 빈 'operations:' 아래의 열 0 대시는 이제 앞단(yamlLogicalLines)이 두 칸 들여 넘긴다 — 여기에 닿는 것은 앵커 · 태그가 붙은
        // 'operations: &ops' 꼴이다(2026-12-26 확인).
        bool zeroIndentOpItem = (indent == 0 && section == Section::OPERATIONS &&
                                 trimmed[0] == '-' && (trimmed.size() == 1 || trimmed[1] == ' '));

        // Top-level keys (indent 0)
        if (indent == 0 && !zeroIndentOpItem) {
            pendingOpDashIndent = -1;
            inLayersList = false;
            inLayerItem = false;
            inTargetsList = false;
            inTargetItem = false;
            inOperationItem = false;

            size_t colonPos = trimmed.find(':');
            if (colonPos != std::string::npos) {
                std::string key = trim(trimmed.substr(0, colonPos));
                // 따옴표를 떼지 않아 'output: "qa"' 가 '"qa".k' 로 써졌다
                std::string val = stripQuotes(trim(stripComment(trimmed.substr(colonPos + 1))));

                if (key == "base_model") {
                    config.baseModel = val;
                    section = Section::NONE;
                } else if (key == "output") {
                    config.output = val;
                    section = Section::NONE;
                } else if (key == "dynamic_relaxation" || key == "dynain_embed") {
                    // 참 · 거짓은 공통 규칙(yamlBoolValue — True · TRUE · on 도 참)으로 읽는다(2026-12-04). 예전엔 소문자
                    // true · yes · 1 만 참이라 PyYAML 이 참으로 읽는 'dynain_embed: True' 를 조용히 거짓으로 읽었다
                    bool ok = true;
                    const bool on = KooRemapper::yamlBoolValue(val, ok);
                    if (!ok) throw std::runtime_error(key + " 값 '" + val + "' 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라");
                    if (key == "dynamic_relaxation") config.dynamicRelaxation = on;
                    else config.dynainEmbed = on;
                    section = Section::NONE;
                } else if (key == "flatten_includes") {
                    bool ok = true;
                    config.flattenIncludes = KooRemapper::yamlBoolValue(val, ok);
                    if (!ok) throw std::runtime_error("flatten_includes 값 '" + val + "' 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라");
                    section = Section::NONE;
                } else if (key == "strict_no_write") {
                    // `--strict-no-write` 의 YAML 꼴(2026-12-03 D18) — 참 · 거짓 말고는 거절(오타를 조용히 거짓으로 읽지 않는다)
                    bool ok = true;
                    config.strictNoWrite = KooRemapper::yamlBoolValue(val, ok);
                    if (!ok) throw std::runtime_error("strict_no_write 값 '" + val + "' 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라");
                    section = Section::NONE;
                } else if (key == "operations") {
                    section = Section::OPERATIONS;
                    inOperationItem = false;
                } else if (key == "material") {
                    section = Section::MATERIAL;
                    inOperationItem = false;
                } else {
                    // 모르는 최상위 키(notes·tags·version 등)도 앞 블록을 닫는다 — 예전엔 section 이
                    // OPERATIONS 로 남아, operations 가 끝난 뒤 열 0 의 '- ' 줄이 유령 operation 으로 실행됐다
                    warnKey(topGuard, key, "");   // D12 — 경고 한 줄(rc 그대로)
                    section = Section::NONE;
                    inOperationItem = false;
                }
            } else {
                // 값 없는 최상위 스칼라 줄도 마찬가지로 앞 블록을 닫는다
                section = Section::NONE;
                inOperationItem = false;
            }
            continue;
        }

        // Parse based on current section
        if (section == Section::OPERATIONS) {
            // Exit layer context if we've dedented back to or below the layers: key level
            if ((inLayersList || inLayerItem) && indent <= layersKeyIndent) {
                inLayersList = false;
                inLayerItem = false;
            }

            // Exit targets context if we've dedented back to or below the targets: key level
            if ((inTargetsList || inTargetItem) && indent <= targetsKeyIndent) {
                inTargetsList = false;
                inTargetItem = false;
            }

            // --- IGA targets list items: "    - target_pid: 3" ---
            if (inTargetsList && indent > targetsKeyIndent && trimmed[0] == '-' && trimmed.size() >= 2 && trimmed[1] == ' ') {
                std::string afterDash = trim(trimmed.substr(2));
                if (afterDash.find(':') == std::string::npos || config.operations.empty() ||
                    config.operations.back().type != AssemblyOperation::IGA)
                    continue;
                config.operations.back().iga.targets.push_back(IGATargetConfig());
                inTargetItem = true;
                // ★대시 줄 키도 하위 줄과 같은 집합으로 읽는다(2026-12-23) — 전엔 target_pid · target_pids · target_name · exclude_name 만 읽어 첫 줄의
                //   element_size · ir · pr …를 말없이 버렸다(플랫폼의 키 차례(짧은 것부터)로는 ir · pr 이 첫 줄에 온다)
                trimmed = afterDash;
            }

            // --- IGA target item sub-keys ---
            if (inTargetItem && !config.operations.empty() &&
                config.operations.back().type == AssemblyOperation::IGA &&
                !config.operations.back().iga.targets.empty()) {
                size_t colonPos = trimmed.find(':');
                if (colonPos != std::string::npos) {
                    std::string key = trim(trimmed.substr(0, colonPos));
                    std::string val = trim(stripComment(trimmed.substr(colonPos + 1)));
                    auto& tgt = config.operations.back().iga.targets.back();
                    warnKey(igaTargetGuard, key, "targets[] 항목");   // D12
                    // String fields handled outside the try (std::stoi would throw)
                    if (key == "target_name") { tgt.targetName = stripQuotes(val); continue; }
                    if (key == "exclude_name") { tgt.excludeName = stripQuotes(val); continue; }
                    if (key == "target_pids") { tgt.targetPids = parsePidList(val, "target_pids"); continue; }
                    if (key == "target_pid") tgt.targetPid = yamlInt("target_pid", val);
                    else if (key == "element_size") tgt.elementSize = yamlReal("element_size", val);
                    else if (key == "element_size_r") tgt.elementSizeR = yamlReal("element_size_r", val);
                    else if (key == "element_size_s") tgt.elementSizeS = yamlReal("element_size_s", val);
                    else if (key == "element_size_t") tgt.elementSizeT = yamlReal("element_size_t", val);
                    else if (key == "offset") tgt.offset = yamlReal("offset", val);
                    else if (key == "bbox_scale") tgt.bboxScale = yamlReal("bbox_scale", val);
                    else if (key == "bbox_scale_r") tgt.bboxScaleR = yamlReal("bbox_scale_r", val);
                    else if (key == "bbox_scale_s") tgt.bboxScaleS = yamlReal("bbox_scale_s", val);
                    else if (key == "bbox_scale_t") tgt.bboxScaleT = yamlReal("bbox_scale_t", val);
                    else if (key == "ir") tgt.ir = yamlInt("ir", val);
                    else if (key == "styp") tgt.styp = yamlInt("styp", val);
                    else if (key == "tollg") tgt.tollg = yamlReal("tollg", val);
                    else if (key == "pr") tgt.pr = yamlInt("pr", val);
                    else if (key == "ps") tgt.ps = yamlInt("ps", val);
                    else if (key == "pt") tgt.pt = yamlInt("pt", val);
                    else if (key == "nisr") tgt.nisr = yamlInt("nisr", val);
                    else if (key == "niss") tgt.niss = yamlInt("niss", val);
                    else if (key == "nist") tgt.nist = yamlInt("nist", val);
                    continue;
                }
            }

            // --- Layer list items: "      - thickness: 0.5" ---
            // Only match if indent is strictly greater than layers: key indent (to avoid matching next operation's "  - type:")
            // '-' 만 있는 줄로 여는 층 항목도 정상 YAML 이다 — 키는 다음 줄부터 온다.
            // 예전엔 '- ' 만 항목으로 보아 그런 층 목록을 하나도 못 읽고 'no layers defined' 로 거부했다.
            if (inLayersList && indent > layersKeyIndent && trim(stripComment(trimmed)) == "-" &&
                !config.operations.empty() &&
                config.operations.back().type == AssemblyOperation::RESTACK) {
                config.operations.back().restack.layers.push_back(RestackLayer());
                inLayerItem = true;
                continue;
            }
            if (inLayersList && indent > layersKeyIndent && trimmed[0] == '-' && trimmed.size() >= 2 && trimmed[1] == ' ') {
                std::string afterDash = trim(trimmed.substr(2));
                keyCol = indent + (int)trimmed.find_first_not_of(" ", 1);
                bool opened = false;
                if (afterDash.find(':') != std::string::npos &&
                    !config.operations.empty() &&
                    config.operations.back().type == AssemblyOperation::RESTACK) {
                    config.operations.back().restack.layers.push_back(RestackLayer());
                    inLayerItem = true;
                    // 대시 줄 키도 하위 줄과 같은 집합으로 읽는다 — 예전엔 thickness·title 만 읽어
                    // '- num_elements: 4' 가 조용히 버려졌고 단독 restack 과 결과가 갈렸다
                    trimmed = afterDash;
                    opened = true;
                }
                if (!opened) continue;
                // 아래 층 하위 키 처리로 이어진다
            }

            // --- Layer item sub-keys: "        material_card: |" ---
            if (inLayerItem && !inOperationItem) {
                // This shouldn't happen - inLayerItem implies we're inside layers
            }
            if (inLayerItem) {
                size_t colonPos = trimmed.find(':');
                if (colonPos != std::string::npos) {
                    std::string key = trim(trimmed.substr(0, colonPos));
                    // 카드 키는 따옴표·이스케이프를 스스로 풀어야 해서 주석·따옴표를 떼기 전 원값도 남긴다
                    std::string rawVal = trim(trimmed.substr(colonPos + 1));
                    std::string val = stripQuotes(trim(stripComment(trimmed.substr(colonPos + 1))));

                    if (!config.operations.empty() &&
                        config.operations.back().type == AssemblyOperation::RESTACK &&
                        !config.operations.back().restack.layers.empty()) {
                        auto& layer = config.operations.back().restack.layers.back();
                        warnKey(layerGuard, key, "layers[] 항목");   // D12
                        if (key == "thickness") {
                            layer.thickness = yamlReal("thickness", val);
                        } else if (key == "num_elements" || key == "nz") {
                            layer.numElements = yamlInt(key, val);
                        } else if (key == "element_type") {
                            layer.elementType = val;
                        } else if (key == "title" || key == "name") {
                            layer.title = val;
                        } else if (key == "pid") {
                            layer.pid = yamlInt("pid", val);
                        } else if (key == "czm_normal") {
                            layer.czmNormal = yamlReal("czm_normal", val);
                        } else if (key == "czm_shear") {
                            layer.czmShear = yamlReal("czm_shear", val);
                        } else if (key == "material_card") {
                            layer.materialCard = readCardValue("material_card", rawVal, keyCol, li,
                                                               MaterialCardTarget::RESTACK_LAYER);
                        }
                    }
                    continue;
                }
            }

            // --- Matdb materials rule list items: "      - match: STS304" ---
            if (inMatdbRulesList && indent > matdbRulesKeyIndent && trimmed[0] == '-' && trimmed.size() >= 2 && trimmed[1] == ' ') {
                std::string afterDash = trim(trimmed.substr(2));
                if (afterDash.find(':') == std::string::npos || config.operations.empty() ||
                    config.operations.back().type != AssemblyOperation::MATDB)
                    continue;
                config.operations.back().matdb.rules.push_back(MatdbMaterialRule());
                inMatdbRuleItem = true;
                // ★대시 줄 키도 하위 줄과 같은 집합으로 읽는다(2026-12-23) — 전엔 match · match_part · mid 만 읽어 첫 줄의 mat_type · thermal 을 말없이 버렸다
                trimmed = afterDash;
            }

            // --- Matdb rule item sub-keys ---
            if (inMatdbRuleItem && indent > matdbRulesKeyIndent) {
                size_t colonPos = trimmed.find(':');
                if (colonPos != std::string::npos) {
                    std::string key = trim(trimmed.substr(0, colonPos));
                    std::string val = trim(stripComment(trimmed.substr(colonPos + 1)));

                    if (!config.operations.empty() &&
                        config.operations.back().type == AssemblyOperation::MATDB &&
                        !config.operations.back().matdb.rules.empty()) {
                        auto& rule = config.operations.back().matdb.rules.back();
                        warnKey(matdbRuleGuard, key, "materials[] 항목");   // D12
                        if (key == "match") rule.match = stripQuotes(val);
                        else if (key == "match_part") rule.matchPart = stripQuotes(val);
                        else if (key == "mid") { rule.mid = yamlInt("mid", val); }
                        else if (key == "mat_type") rule.matType = stripQuotes(val);
                        else if (key == "thermal") { if (!yamlBlank(val)) rule.thermalOverride = yamlBool(key, val, false) ? 1 : 0; }
                    }
                    continue;
                }
            }

            // Exit matdb rules list when indent decreases
            if (inMatdbRulesList && indent <= matdbRulesKeyIndent) {
                inMatdbRulesList = false;
                inMatdbRuleItem = false;
            }

            // --- Load cases curve points: "        - [0.0, 1.0]" ---
            // 값 없는 대시 줄(「-」 하나)도 항목이다 — 수 목록 규칙이 rc 1 로 알린다(2026-12-13 결정 · 예전엔 그 줄을 지나쳐 점이 빠졌다)
            if (inLoadCurveList && indent > loadCurveKeyIndent && trimmed[0] == '-' && (trimmed.size() == 1 || trimmed[1] == ' ')) {
                // 주석을 떼지 않아 '- [0.0, 0.0]   # 주석' 점이 ']' 로 끝나지 않는다며 빠졌다
                std::string rest = trim(stripComment(trimmed.substr(std::min<size_t>(2, trimmed.size()))));
                // 괄호 목록 꼴로 수 둘 [t, v](사용자 결정 Q5 — 그 밖 · 원소 수가 틀리면 rc 1 · 예전엔 그 점을 말없이 버렸다)
                const std::vector<double> tv = yamlRealList("curve", rest, 2);
                if (!config.operations.empty() && config.operations.back().type == AssemblyOperation::LOAD &&
                    !config.operations.back().load.loads.empty()) {
                    LoadCurvePoint pt;
                    pt.time = tv[0];
                    pt.value = tv[1];
                    config.operations.back().load.loads.back().curve.push_back(pt);
                }
                continue;
            }

            // Exit load curve list when indent decreases
            if (inLoadCurveList && indent <= loadCurveKeyIndent) {
                inLoadCurveList = false;
            }

            // --- Contact actions list items — `- ` 로 시작하는 줄이면 첫 키가 무엇이든 새 항목이다(10-24) ---
            //   ⚠ 예전엔 첫 키가 action · type 일 때만 읽고 나머지(`- slave: { pid: 1 }` 처럼 첫 키가 다른 항목)는 버렸고, 인라인
            //   `slave: { pid: 1 }` 을 `stoi` 로 읽다 실패하면 버렸고, `pids:` 밑 블록 목록의 `- 3` 줄을 새 항목 줄로 오인해 버렸다 —
            //   그 접촉은 slave 가 비어 **아무 말 없이 만들어지지 않았다**(rc 0). 못 읽는 숫자도 조용히 버렸다(`catch(...){}`).
            if (inContactActionsList && indent > contactActionsKeyIndent && trimmed[0] == '-' &&
                (trimmed.size() == 1 || trimmed[1] == ' ') &&
                !config.operations.empty() && config.operations.back().type == AssemblyOperation::CONTACT) {
                const std::string afterDash = stripQuotes(trim(stripComment(trimmed.substr(1))));
                if (contactPidList && !afterDash.empty() && afterDash.find(':') == std::string::npos) {
                    int v = 0;   // `pids:` 밑 블록 목록의 한 항목
                    if (!caParseInt(afterDash, v))
                        throw std::runtime_error("[contact] pids 의 항목 '" + afterDash + "' 을 정수로 읽지 못했다");
                    contactPidList->push_back(v);
                    continue;
                }
                contactPidList = nullptr;
                config.operations.back().contact.actions.push_back(ContactAction{});
                inContactActionItem = true;
                inContactSlave = false;
                inContactMaster = false;
                if (afterDash.empty()) continue;   // `-` 만 있는 줄 — 키는 다음 줄부터
                trimmed = trim(trimmed.substr(1));  // 같은 줄의 첫 키를 아래 하위 키 처리로 넘긴다
            }

            // --- Contact action item sub-keys ---
            if (inContactActionItem && indent > contactActionsKeyIndent) {
                size_t colonPos = trimmed.find(':');
                if (colonPos != std::string::npos &&
                    !config.operations.empty() &&
                    config.operations.back().type == AssemblyOperation::CONTACT &&
                    !config.operations.back().contact.actions.empty()) {
                    contactPidList = nullptr;
                    std::string key = trim(trimmed.substr(0, colonPos));
                    // contact·load·boundary·rbe 목록 값은 예전엔 주석을 떼지 않아 '- action: create   # 주석' 을 모르는 action 으로 봤다
                    std::string val = stripQuotes(trim(stripComment(trimmed.substr(colonPos + 1))));
                    auto& cact = config.operations.back().contact.actions.back();
                    refuseTargetPid(key);
                    warnKey(contactGuard, key, "contacts[] 항목");   // D12
                    auto bad = [&](bool integer) {
                        return std::runtime_error("[contact] '" + key + ": " + val + "' — " + (integer ? "정수" : "수") +
                                                  "로 읽을 수 없다");
                    };
                    auto num = [&](double& dst) { if (!caParseNum(val, dst)) throw bad(false); };
                    auto inum = [&](int& dst) { if (!caParseInt(val, dst)) throw bad(true); };
                    auto onum = [&](std::optional<double>& dst) { double v = 0; num(v); dst = v; };
                    auto oint = [&](std::optional<int>& dst) { int v = 0; inum(v); dst = v; };
                    // slave/master 쪽 키 하나 — 블록 꼴(`pid: 3`)과 인라인 꼴(`{ pid: 3, as_segment: true }`)이 같은 규칙
                    auto sideKey = [&](ContactSide& side, const std::string& k, const std::string& v) {
                        refuseTargetPid(k);
                        if (k == "pid") {
                            if (!caParseInt(v, side.pid))
                                throw std::runtime_error("[contact] '" + k + ": " + v + "' — 정수로 읽을 수 없다");
                        } else if (k == "pids") {
                            if (v.empty()) { side.pids.clear(); contactPidList = &side.pids; return; }   // 블록 목록이 따라온다
                            side.pids.clear();
                            std::string t = v;
                            for (auto& ch : t) if (ch == '[' || ch == ']' || ch == ',') ch = ' ';
                            std::istringstream iss(t);
                            std::string tok;
                            while (iss >> tok) {
                                int x = 0;
                                if (!caParseInt(tok, x))
                                    throw std::runtime_error("[contact] pids 의 항목 '" + tok + "' 을 정수로 읽지 못했다");
                                side.pids.push_back(x);
                            }
                        } else if (k == "as_segment") {
                            side.asSegment = yamlBool(k, v, side.asSegment);
                        } else if (k == "facing") {
                            side.facing = yamlBool(k, v, side.facing);
                        }
                    };

                    // Slave/master sub-sections
                    if (key == "slave" || key == "master") {
                        inContactSlave = (key == "slave");
                        inContactMaster = !inContactSlave;
                        ContactSide& side = inContactSlave ? cact.slave : cact.master;
                        if (!val.empty() && val.front() == '{') {
                            // 인라인 꼴 — 괄호 안을 대괄호 밖의 쉼표로 가른다
                            std::string inner = val.substr(1);
                            const size_t close = inner.rfind('}');
                            if (close == std::string::npos)
                                throw std::runtime_error("[contact] '" + key + ": " + val + "' — 닫는 } 가 없다");
                            inner = inner.substr(0, close);
                            std::vector<std::string> pairs;
                            std::string cur;
                            int depth = 0;
                            for (char ch : inner) {
                                if (ch == '[') ++depth;
                                if (ch == ']') --depth;
                                if (ch == ',' && depth == 0) { pairs.push_back(cur); cur.clear(); }
                                else cur += ch;
                            }
                            if (!trim(cur).empty()) pairs.push_back(cur);
                            for (const auto& pr : pairs) {
                                const size_t c2 = pr.find(':');
                                if (c2 == std::string::npos) continue;
                                sideKey(side, trim(pr.substr(0, c2)), stripQuotes(trim(pr.substr(c2 + 1))));
                            }
                            inContactSlave = inContactMaster = false;
                        } else if (!val.empty()) {
                            sideKey(side, "pid", val);   // `slave: 3`
                        }
                    } else if (key == "pid" || key == "pids" || key == "as_segment" || key == "facing") {
                        if (inContactSlave) sideKey(cact.slave, key, val);
                        else if (inContactMaster) sideKey(cact.master, key, val);
                    } else if (key == "action") cact.action = val;
                    else if (key == "type" || key == "contact_type") cact.type = val;
                    else if (key == "friction") onum(cact.friction);
                    else if (key == "title") cact.title = val;
                    else if (key == "title_prefix") cact.titlePrefix = val;
                    else if (key == "scope") cact.scope = val;
                    else if (key == "tolerance") num(cact.tolerance);
                    else if (key == "normal_angle") num(cact.normalAngle);
                    else if (key == "auto_create") cact.autoCreate = yamlBool(key, val, cact.autoCreate);
                    else if (key == "skip_existing") { if (const std::string why = ctSkipExisting(val, cact.skipExisting); !why.empty()) throw std::runtime_error(why); }
                    else if (key == "subtract_existing") cact.subtractExisting = yamlBool(key, val, cact.subtractExisting);
                    // 흐름 목록 칸은 따옴표 밖 쉼표에서만 가르고 칸마다 따옴표를 푼다(공통 규칙 · util/YamlComment.h — 예전엔
                    //   쉼표마다 갈랐고 칸의 따옴표도 남아 '["CUBE"]' 가 '"CUBE"' 로 아무 파트와도 맞지 않았다 · 2026-12-03)
                    else if (key == "include" || key == "exclude") {   // 목록이 아닌 한 낱말도 받는다 — 단독 contact 와 같다(2026-12-23 · 예전엔 말없이 버렸다)
                        const bool list = val.size() >= 2 && val.front() == '[' && val.back() == ']';
                        for (const std::string& tok : yamlFlowListItems(list ? val.substr(1, val.size() - 2) : val))
                            if (!tok.empty()) (key == "include" ? cact.includeKeys : cact.excludeKeys).push_back(tok);
                    }
                    // 필수 카드(TIEBREAK Card 4 · THRM 1) — 단독 contact 와 같은 키 · 같은 규칙(ct_applyMandatory, 10-24)
                    else if (key == "option") oint(cact.card.option);
                    else if (key == "nfls") onum(cact.card.nfls);
                    else if (key == "sfls") onum(cact.card.sfls);
                    else if (key == "param") onum(cact.card.param);
                    else if (key == "eraten") onum(cact.card.eraten);
                    else if (key == "erates") onum(cact.card.erates);
                    else if (key == "ct2cn") onum(cact.card.ct2cn);
                    else if (key == "k") onum(cact.card.k);
                    else if (key == "frad") onum(cact.card.frad);
                    else if (key == "h0") onum(cact.card.h0);
                    else if (key == "lmin") onum(cact.card.lmin);
                    else if (key == "lmax") onum(cact.card.lmax);
                    else if (key == "ftosa" || key == "chlm") onum(cact.card.ftosa);   // chlm — 옛 이름(3D 접촉에서 이 칸은 FTOSA)
                    else if (key == "bc_flag" || key == "bc_flg") oint(cact.card.bcflag);
                    else if (key == "algo") oint(cact.card.algo);
                    continue;
                }
            }

            // Exit contact actions list when indent decreases
            if (inContactActionsList && indent <= contactActionsKeyIndent) {
                inContactActionsList = false;
                inContactActionItem = false;
                inContactSlave = false;
                inContactMaster = false;
            }

            // --- Load cases list items: "      - part: 3" ---
            if (inLoadCasesList && !inLoadCurveList && indent > loadCasesKeyIndent && trimmed[0] == '-' && trimmed.size() >= 2 && trimmed[1] == ' ') {
                std::string afterDash = trim(trimmed.substr(2));
                if (afterDash.find(':') == std::string::npos || config.operations.empty() ||
                    config.operations.back().type != AssemblyOperation::LOAD)
                    continue;
                config.operations.back().load.loads.push_back(LoadCase());
                inLoadCaseItem = true;
                inLoadCurveList = false;
                // ★대시 줄 키도 하위 줄과 같은 집합으로 읽는다(2026-12-13) — 예전엔 part · mode · value · select 만 읽어 첫 줄에 둔 direction ·
                //   angle · set_id · contact_id · curve 를 말없이 버렸다. 층(layers)과 같은 꼴로 아래 하위 키 처리로 넘긴다
                trimmed = afterDash;
            }

            // --- Load case item sub-keys ---
            if (inLoadCaseItem && indent > loadCasesKeyIndent) {
                size_t colonPos = trimmed.find(':');
                if (colonPos != std::string::npos &&
                    !config.operations.empty() &&
                    config.operations.back().type == AssemblyOperation::LOAD &&
                    !config.operations.back().load.loads.empty()) {
                    std::string key = trim(trimmed.substr(0, colonPos));
                    std::string val = stripQuotes(trim(stripComment(trimmed.substr(colonPos + 1))));
                    auto& lcase = config.operations.back().load.loads.back();
                    refuseTargetPid(key);
                    warnKey(loadGuard, key, "loads[] 항목");   // D12

                    if (key == "curve") {
                        inLoadCurveList = true;
                        loadCurveKeyIndent = indent;
                    } else if (key == "direction") {   // 괄호 목록 꼴로 수 셋(사용자 결정 Q5 — 그 밖 · 빈 목록 · 원소 수가 틀리면 rc 1 · 예전엔 말없이 버렸다)
                        const std::vector<double> d = yamlRealList("direction", val, 3);
                        for (int di = 0; di < 3; ++di) lcase.direction[di] = d[di];
                    } else if (key == "part") {
                        yamlPartRef(val, lcase.pid, lcase.partName);
                    } else if (key == "mode") lcase.mode = val;
                    else if (key == "value") { lcase.value = yamlReal("value", val); }
                    else if (key == "select") lcase.select = val;
                    else if (key == "angle") { lcase.angle = yamlReal("angle", val); }
                    else if (key == "set_id") { lcase.setId = yamlInt("set_id", val); }
                    else if (key == "contact_id") { lcase.contactId = yamlInt("contact_id", val); }
                    continue;
                }
            }

            // Exit load cases list when indent decreases
            if (inLoadCasesList && indent <= loadCasesKeyIndent) {
                inLoadCasesList = false;
                inLoadCaseItem = false;
                inLoadCurveList = false;
            }

            // --- Boundary list items: "      - part: 3" ---
            if (inBoundaryList && indent > boundaryListKeyIndent && trimmed[0] == '-' && trimmed.size() >= 2 && trimmed[1] == ' ') {
                std::string afterDash = trim(trimmed.substr(2));
                if (afterDash.find(':') == std::string::npos || config.operations.empty() ||
                    config.operations.back().type != AssemblyOperation::BOUNDARY)
                    continue;
                config.operations.back().boundary.boundaries.push_back(BoundaryCase());
                inBoundaryItem = true;
                // ★대시 줄 키도 하위 줄과 같은 집합으로 읽는다(2026-12-13) — 예전엔 part · dof · select 만 읽어 첫 줄의 direction · angle ·
                //   set_id · dofx … 를 말없이 버렸다(direction 이 영벡터인 채 면을 골랐다)
                trimmed = afterDash;
            }

            // --- Boundary item sub-keys ---
            if (inBoundaryItem && indent > boundaryListKeyIndent) {
                size_t colonPos = trimmed.find(':');
                if (colonPos != std::string::npos &&
                    !config.operations.empty() &&
                    config.operations.back().type == AssemblyOperation::BOUNDARY &&
                    !config.operations.back().boundary.boundaries.empty()) {
                    std::string key = trim(trimmed.substr(0, colonPos));
                    std::string val = stripQuotes(trim(stripComment(trimmed.substr(colonPos + 1))));
                    auto& bcase = config.operations.back().boundary.boundaries.back();
                    refuseTargetPid(key);
                    warnKey(boundaryGuard, key, "boundaries[] 항목");   // D12

                    if (key == "part") {
                        yamlPartRef(val, bcase.pid, bcase.partName);
                    } else if (key == "dof") { bcase.dof = val; bcase.dofWritten = true; }
                    else if (key == "select") bcase.select = val;
                    else if (key == "angle") { bcase.angle = yamlReal("angle", val); }
                    else if (key == "set_id") { bcase.setId = yamlInt("set_id", val); }
                    else if (key == "dofx") { bcase.dofx = yamlInt("dofx", val); bcase.dofCells |= 1; }
                    else if (key == "dofy") { bcase.dofy = yamlInt("dofy", val); bcase.dofCells |= 2; }
                    else if (key == "dofz") { bcase.dofz = yamlInt("dofz", val); bcase.dofCells |= 4; }
                    else if (key == "dofrx") { bcase.dofrx = yamlInt("dofrx", val); bcase.dofCells |= 8; }
                    else if (key == "dofry") { bcase.dofry = yamlInt("dofry", val); bcase.dofCells |= 16; }
                    else if (key == "dofrz") { bcase.dofrz = yamlInt("dofrz", val); bcase.dofCells |= 32; }
                    else if (key == "direction") {   // 괄호 목록 꼴로 수 셋(사용자 결정 Q5 — 그 밖 · 빈 목록 · 원소 수가 틀리면 rc 1 · 예전엔 말없이 버렸다)
                        const std::vector<double> d = yamlRealList("direction", val, 3);
                        for (int di = 0; di < 3; ++di) bcase.direction[di] = d[di];
                    }
                    continue;
                }
            }

            // Exit boundary list when indent decreases
            if (inBoundaryList && indent <= boundaryListKeyIndent) {
                inBoundaryList = false;
                inBoundaryItem = false;
            }

            // --- RBE list items: "      - part: 9" ---
            if (inRbeList && indent > rbeListKeyIndent && trimmed[0] == '-' && trimmed.size() >= 2 && trimmed[1] == ' ') {
                std::string afterDash = trim(trimmed.substr(2));
                if (afterDash.find(':') == std::string::npos || config.operations.empty() ||
                    config.operations.back().type != AssemblyOperation::RBE)
                    continue;
                config.operations.back().rbe.constraints.push_back(RbeCase());
                inRbeItem = true;
                // ★대시 줄 키도 하위 줄과 같은 집합으로 읽는다(2026-12-13) — 예전엔 part · select · type · mode 만 읽어 첫 줄의 direction ·
                //   angle 을 말없이 버렸다
                trimmed = afterDash;
            }

            // --- RBE item sub-keys ---
            if (inRbeItem && indent > rbeListKeyIndent) {
                size_t colonPos = trimmed.find(':');
                if (colonPos != std::string::npos &&
                    !config.operations.empty() &&
                    config.operations.back().type == AssemblyOperation::RBE &&
                    !config.operations.back().rbe.constraints.empty()) {
                    std::string key = trim(trimmed.substr(0, colonPos));
                    std::string val = stripQuotes(trim(stripComment(trimmed.substr(colonPos + 1))));
                    auto& rcase = config.operations.back().rbe.constraints.back();
                    refuseTargetPid(key);
                    warnKey(rbeGuard, key, "constraints[] 항목");   // D12

                    if (key == "part") {
                        yamlPartRef(val, rcase.pid, rcase.partName);
                    } else if (key == "select") rcase.select = val;
                    else if (key == "type") rcase.type = val;
                    else if (key == "mode") rcase.mode = val;
                    else if (key == "angle") { rcase.angle = yamlReal("angle", val); }
                    else if (key == "direction") {   // 괄호 목록 꼴로 수 셋(사용자 결정 Q5 — 그 밖 · 빈 목록 · 원소 수가 틀리면 rc 1 · 예전엔 말없이 버렸다)
                        const std::vector<double> d = yamlRealList("direction", val, 3);
                        for (int di = 0; di < 3; ++di) rcase.direction[di] = d[di];
                    }
                    continue;
                }
            }

            // Exit RBE list when indent decreases
            if (inRbeList && indent <= rbeListKeyIndent) {
                inRbeList = false;
                inRbeItem = false;
            }

            // indent points 목록은 들여쓰기로 끝낸다 — 예전엔 다음 '- type:' 오퍼레이션까지 점으로 삼켜 그 op 가 사라졌다
            if (inPointsList && indent < pointsKeyIndent) {
                inPointsList = false;
            }

            // '-' 만 있는 줄 — 키가 다음 줄에 오는 항목은 앞단(yamlLogicalLines)이 한 줄로 합쳐 넘긴다(2026-12-23). 여기 남는 것은 빈 항목(건너뛴다)과
            // 목록 속 목록('-' 다음 줄이 '- type: …')이다 — 뒤의 것은 '- - type' 이 되어 아래에서 거절된다(2026-12-26 확인).
            if (pendingOpDashIndent >= 0) {
                if (indent > pendingOpDashIndent) trimmed = "- " + trimmed;
                pendingOpDashIndent = -1;
            }
            if (!inPointsList && !inMatdbRulesList && !inLoadCasesList && !inContactActionsList &&
                !inBoundaryList && !inRbeList && !inLayersList && !inMaterialCardsList &&
                trim(stripComment(trimmed)) == "-") {
                pendingOpDashIndent = indent;
                continue;
            }

            // --- Operation list item start: "  - type: replace" ---
            if (!inPointsList && !inMatdbRulesList && !inLoadCasesList && !inContactActionsList && !inBoundaryList && !inRbeList && trimmed[0] == '-' && trimmed.size() >= 2 && trimmed[1] == ' ') {
                inLayersList = false;
                inLayerItem = false;
                inTargetsList = false;
                inTargetItem = false;
                inDataBboxSection = false;
                inShapeSection = false;
                inPointsList = false;
                inMatdbRulesList = false;
                inMatdbRuleItem = false;

                // 주석을 먼저 떼야 '- |   # 주석: 값' 처럼 주석 안의 ':' 를 키로 보고 빈 op 를 만들지 않는다
                std::string afterDash = trim(stripComment(trimmed.substr(2)));
                size_t colonPos = afterDash.find(':');
                if (colonPos != std::string::npos) {
                    std::string key = trim(afterDash.substr(0, colonPos));
                    std::string val = stripQuotes(trim(stripComment(afterDash.substr(colonPos + 1))));

                    AssemblyOperation op;
                    if (key == "type") {
                        if (val == "replace") {
                            op.type = AssemblyOperation::REPLACE;
                        } else if (val == "squeeze") {
                            op.type = AssemblyOperation::SQUEEZE;
                        } else if (val == "restack") {
                            op.type = AssemblyOperation::RESTACK;
                        } else if (val == "bend") {
                            op.type = AssemblyOperation::BEND;
                        } else if (val == "indent") {
                            op.type = AssemblyOperation::INDENT;
                        } else if (val == "formstrain") {
                            op.type = AssemblyOperation::FORMSTRAIN;
                        } else if (val == "tet10") {
                            op.type = AssemblyOperation::TET10_CONVERT;
                            op.tet10.convertType = "tet10";
                        } else if (val == "hex20") {
                            op.type = AssemblyOperation::TET10_CONVERT;
                            op.tet10.convertType = "hex20";
                        } else if (val == "quad8") {
                            op.type = AssemblyOperation::TET10_CONVERT;
                            op.tet10.convertType = "quad8";
                        } else if (val == "tria6") {
                            op.type = AssemblyOperation::TET10_CONVERT;
                            op.tet10.convertType = "tria6";
                        } else if (val == "refine") {
                            op.type = AssemblyOperation::REFINE;
                        } else if (val == "elform") {
                            op.type = AssemblyOperation::ELFORM;
                        } else if (val == "disconnect") {
                            op.type = AssemblyOperation::DISCONNECT;
                        } else if (val == "iga") {
                            op.type = AssemblyOperation::IGA;
                        } else if (val == "warpage") {
                            op.type = AssemblyOperation::WARPAGE;
                        } else if (val == "offset") {
                            op.type = AssemblyOperation::OFFSET;
                        } else if (val == "matswap") {
                            op.type = AssemblyOperation::MATSWAP;
                        } else if (val == "matdb") {
                            op.type = AssemblyOperation::MATDB;
                        } else if (val == "load") {
                            op.type = AssemblyOperation::LOAD;
                        } else if (val == "contact") {
                            op.type = AssemblyOperation::CONTACT;
                        } else if (val == "boundary") {
                            op.type = AssemblyOperation::BOUNDARY;
                        } else if (val == "rbe") {
                            op.type = AssemblyOperation::RBE;
                        } else if (val == "wrap") {
                            op.type = AssemblyOperation::WRAP;
                        } else if (val == "update") {
                            op.type = AssemblyOperation::UPDATE;
                        } else if (val == "database") {
                            op.type = AssemblyOperation::DATABASE;
                        } else if (val == "control") {
                            op.type = AssemblyOperation::CONTROL;
                        } else if (val == "generate") {
                            op.type = AssemblyOperation::GENERATE;
                        } else if (val == "fillet") {
                            op.type = AssemblyOperation::FILLET;
                        } else if (val == "cnrb2solid") {
                            op.type = AssemblyOperation::CNRB2SOLID;
                        } else if (val == "hfdamp") {
                            op.type = AssemblyOperation::HFDAMP;
                        } else if (val == "battery") {
                            op.type = AssemblyOperation::BATTERY;
                        } else if (val == "split") {
                            op.type = AssemblyOperation::SPLIT;
                        } else if (val == "merge") {
                            op.type = AssemblyOperation::MERGE;
                        } else if (val == "strip") {
                            op.type = AssemblyOperation::STRIP;
                        } else if (val == "extract_surface" || val == "extract-surface") {
                            op.type = AssemblyOperation::EXTRACT_SURFACE;
                        } else if (val == "identity") {
                            // 무편집 진입점 — 이 op 의 읽기→쓰기를 **그대로** 태운다. `cat` 복사는 리더가
                            // 떼고 되붙이는 것(CR · 칸 폭)을 하나도 시험하지 못한다(plan2 P1-1 ③).
                            op.type = AssemblyOperation::IDENTITY;
                        } else {
                            throw std::runtime_error("Unknown operation type: " + val);
                        }
                    } else {
                        // type 을 못 읽으면 op.type 이 초기화되지 않은 채 실행돼 '[ERROR] ' 빈 줄로 끝났다
                        throw std::runtime_error("Operation " + std::to_string(config.operations.size() + 1) +
                            ": 항목이 'type' 으로 시작하지 않습니다 ('" + key + "') — operations 항목은 "
                            "'- type: <op>' 로 시작해야 합니다 / an operations item must start with '- type: <op>'");
                    }
                    config.operations.push_back(op);
                    opTypeText = val;
                    inOperationItem = true;
                    continue;
                }
                // If no colon found (e.g., "- |"), don't continue - let other logic handle it
            }

            // --- Indent shape points list: "        - [20, 15]" ---
            if (inPointsList && !config.operations.empty() &&
                config.operations.back().type == AssemblyOperation::INDENT) {
                if (trimmed[0] == '-') {   // 값 없는 대시 줄(「-」 하나)도 항목(2026-12-13 결정 — rc 1)
                    // "- [x, y]" — 괄호 목록 꼴로 수 둘(사용자 결정 Q5 — 괄호 없는 「- 2, 9」 · 원소 수가 틀리면 rc 1 · 예전엔 괄호를 빼도 받고
                    //   쉼표가 없으면 그 점을 말없이 버렸다) · 뒤 주석은 뗀다(Q3)
                    const std::vector<double> xy = yamlRealList("points", trim(stripComment(trimmed.substr(1))), 2);
                    config.operations.back().indent.points.push_back({xy[0], xy[1]});
                    continue;
                }
                // Not a list item → end of points list
                inPointsList = false;
            }

            // --- data_bbox sub-keys ---
            if (inDataBboxSection && !config.operations.empty() &&
                config.operations.back().type == AssemblyOperation::WARPAGE) {
                // Check if we've left the data_bbox section
                if (indent <= dataBboxIndent) {
                    inDataBboxSection = false;
                } else {
                    size_t colonPos = trimmed.find(':');
                    if (colonPos != std::string::npos) {
                        std::string key = trim(trimmed.substr(0, colonPos));
                        std::string val = trim(stripComment(trimmed.substr(colonPos + 1)));
                        auto& wp = config.operations.back().warpage;
                        warnKey(dataBboxGuard, key, "data_bbox 아래");   // D12
                        if (key == "x_min") wp.dataBboxXmin = yamlReal("x_min", val);
                        else if (key == "x_max") wp.dataBboxXmax = yamlReal("x_max", val);
                        else if (key == "y_min") wp.dataBboxYmin = yamlReal("y_min", val);
                        else if (key == "y_max") wp.dataBboxYmax = yamlReal("y_max", val);
                    }
                    continue;  // Skip normal processing for data_bbox sub-keys
                }
            }

            // --- Operation sub-keys ---
            if (inOperationItem && !config.operations.empty()) {
                size_t colonPos = trimmed.find(':');
                if (colonPos != std::string::npos) {
                    std::string key = trim(trimmed.substr(0, colonPos));
                    // 예전엔 따옴표를 남겨 'dat_file: "a.dat"' 같은 값이 따옴표째 경로·이름이 됐다
                    std::string val = stripQuotes(trim(stripComment(trimmed.substr(colonPos + 1))));
                    // 카드 키는 따옴표·이스케이프를 스스로 풀어야 해서 손대기 전 원값도 남긴다
                    std::string opRawVal = trim(trimmed.substr(colonPos + 1));

                    auto& op = config.operations.back();
                    if (!pidSlots(op).list) refuseTargetPid(key, true);
                    warnKey(opGuard, key, "operations[] 항목");   // D12 — 어느 형에도 없는 키
                    // ★맨 위에서만 읽는 키(2026-12-04 · 리뷰 — `strict_no_write: true` 를 항목 안에 두면 아는 키라 경고도 없이 버려졌다).
                    //   항목 안에서는 읽지 않는다 — D12 처럼 경고 한 줄(rc 그대로 · 사용자 결정 2026-12-04 「경고만」 — 글에 「맨 위로 옮겨라」).
                    //   base_model · dynamic_relaxation · dynain_embed ·
                    //   flatten_includes 도 같은 처지라 같이 알린다
                    if ((key == "strict_no_write" || key == "base_model" || key == "dynamic_relaxation" || key == "dynain_embed" ||
                         key == "flatten_includes") && topOnlyWarned.insert(key).second)
                        config.warnings.push_back("[assemble] 맨 위 키 " + key + " 는 operations[] 항목 안에서 읽지 않는다 — 맨 위로 "
                                                  "옮겨라(지금은 쓰지 않았다)");
                    try {
                        // ★파트를 고르는 키 둘을 함께 주면 rc 1(리뷰 8) — 예전엔 뒤 키가 앞 키를 말없이 지웠다(설명서 · 도움말은 「target_pid 하나 |
                        //   target_pids 목록」 둘 중 하나로 적는다). offset 의 source_pid · matswap 의 pid(s) 도 같은 자리를 고르는 키다(2026-12-22)
                        const bool ownPidKey = (op.type == AssemblyOperation::OFFSET && key == "source_pid") ||
                                               (op.type == AssemblyOperation::MATSWAP && (key == "pid" || key == "pids"));
                        if (key == "target_pid" || key == "target_pids" || ownPidKey) {
                            const size_t opIdx = config.operations.size();
                            const std::string& seen = opPidKeySeen.emplace(opIdx, key).first->second;
                            const bool bothOwn = ownPidKey && seen != "target_pid" && seen != "target_pids";   // matswap 의 pid · pids 는 예전 그대로
                            if (seen != key && !bothOwn && cardError.empty())
                                cardError = "Operation " + std::to_string(opIdx) + ": " + seen + " 와 " + key + " 를 함께 줬다 — "
                                            "하나만 적어라(여러 파트면 target_pids: [a, b])";
                        }
                        if (key == "target_pid" ||
                            key == "target_pids" ||
                            (key == "pids" &&
                             op.type != AssemblyOperation::MATSWAP) ||
                            // generate 의 pid 는 만들 파트 번호 — 예전엔 target_pid 로 보내 무시돼 늘 PID 1 이 됐다
                            (key == "pid" &&
                             op.type != AssemblyOperation::MATSWAP &&
                             op.type != AssemblyOperation::GENERATE)) {
                            // 값 규칙(all · N · N-M · [목록])은 단독 명령과 같은 함수 — parsePidValue(readOpPidValue).
                            // ★못 읽는 값은 rc 1(2026-12-04 · 리뷰 6) — 예전엔 둘레의 catch(...) 가 먹어 목록이 빈 채 모든 파트였다.
                            //   다음 줄 처리 전에 던진다(cardError — 이 분기는 catch(...) 안이다)
                            const size_t opIdx = config.operations.size();
                            try { readOpPidValue(op, val); }
                            catch (const std::exception& e) {
                                if (cardError.empty())
                                    cardError = "Operation " + std::to_string(opIdx) + ": " + key + " 값 '" + val + "' — " + e.what() +
                                                " — N · N-M · [N, …] · all 만 받는다";
                            }
                            // 값이 비면 아래 「- N」 줄이 블록 목록이다 — 다음 줄부터 항목마다 읽는다(2026-12-03)
                            if (val.empty()) { opPidBlockIndent = indent; opPidBlockKey = key; opPidBlockItems = 0; }
                        } else if (key == "pid_refs") {
                            // 연산 공통 키 — 여기서 읽어 restack/merge 쪽으로 내려 준다.
                            // 예전엔 읽는 자리가 아예 없어 기본 strict 가 강제됐고,
                            // 에러 메시지가 안내하는 'pid_refs: warn' 이 통하지 않았다.
                            op.pidRefsRaw = val;            // 검증용 원문(허용값 밖도 담는다)
                            parsePidRefPolicy(val, op.pidRefs);
                            op.restack.pidRefs = val;       // ModelAssembler 가 읽는 자리
                            op.merge.pidRefs = val;
                            op.fillet.pidRefs = val;        // fillet 새 파트의 원 PID 참조(G5 · 2026-12-05)
                        } else if (key == "source_pid") {
                            int pid = yamlInt("source_pid", val);
                            if (op.type == AssemblyOperation::OFFSET) {
                                op.offset.sourcePid = pid;
                            }
                        } else if (op.type == AssemblyOperation::BEND) {
                            if (key == "plane") op.bend.plane = val;
                            else if (key == "mode") op.bend.mode = val;
                            else if (key == "source") op.bend.source = val;
                            else if (key == "dat_file") op.bend.datFile = val;
                            else if (key == "dat_top") op.bend.datTop = val;
                            else if (key == "dat_bottom") op.bend.datBottom = val;
                            else if (key == "expression") {
                                // Strip surrounding quotes if present
                                if (val.size() >= 2 &&
                                    ((val.front() == '"' && val.back() == '"') ||
                                     (val.front() == '\'' && val.back() == '\''))) {
                                    op.bend.expression = val.substr(1, val.size() - 2);
                                } else {
                                    op.bend.expression = val;
                                }
                            }
                        } else if (op.type == AssemblyOperation::REPLACE) {
                            if (key == "detail_flat") op.replace.detailFlat = val;
                            else if (key == "shell_bent") op.replace.shellBent = val;
                            else if (key == "simple_bent") op.replace.simpleBent = val;
                            else if (key == "prestress") op.replace.prestress = yamlBool(key, val, op.replace.prestress);
                            else if (key == "flip_input_x") op.replace.flipInputX = yamlBool(key, val, op.replace.flipInputX);
                            else if (key == "flip_input_y") op.replace.flipInputY = yamlBool(key, val, op.replace.flipInputY);
                            else if (key == "flip_input_z") op.replace.flipInputZ = yamlBool(key, val, op.replace.flipInputZ);
                            else if (key == "flip_x")       op.replace.flipX      = yamlBool(key, val, op.replace.flipX);
                            else if (key == "flip_y")       op.replace.flipY      = yamlBool(key, val, op.replace.flipY);
                            else if (key == "flip_z")       op.replace.flipZ      = yamlBool(key, val, op.replace.flipZ);
                        } else if (op.type == AssemblyOperation::SQUEEZE) {
                            if (key == "eps_x") op.squeeze.eps_x = yamlReal("eps_x", val);
                            else if (key == "eps_y") op.squeeze.eps_y = yamlReal("eps_y", val);
                            else if (key == "eps_z") op.squeeze.eps_z = yamlReal("eps_z", val);
                        } else if (op.type == AssemblyOperation::RESTACK) {
                            if (key == "direction") op.restack.direction = val;
                            else if (key == "element_type") op.restack.elementType = val;
                            else if (key == "element_size") { op.restack.elementSize = yamlReal("element_size", val); }
                            else if (key == "interface_contact") op.restack.interfaceContact = val;
                            else if (key == "czm_normal") { op.restack.czmNormal = yamlReal("czm_normal", val); }
                            else if (key == "czm_shear")  { op.restack.czmShear  = yamlReal("czm_shear", val); }
                            else if (key == "drop_height") {   // 값 전체가 수가 아니면(「1,000」 · 「1000mm」 · abc) czm_auto 가 거절한다(J7 · 10차 재검토 R3)
                                bool ok = false;
                                const double v = KooRemapper::yamlNumberValue(val, ok);
                                op.restack.dropHeight = ok ? v : std::nan("");
                            }
                            else if (key == "pid_start") { op.restack.pidStart = yamlInt("pid_start", val); }
                            // 값 검사는 validateOperation 이 한다(단독 restack 과 같은 규칙)
                            else if (key == "pid_refs") {
                                op.pidRefsRaw = val;
                                parsePidRefPolicy(val, op.pidRefs);
                                op.restack.pidRefs = val;   // ModelAssembler 가 읽는 자리
                            }
                            else if (key == "layers") {
                                inLayersList = true;
                                inLayerItem = false;
                                layersKeyIndent = indent;
                            }
                        } else if (op.type == AssemblyOperation::INDENT) {
                            if (key == "plane") op.indent.plane = val;
                            else if (key == "direction") op.indent.direction = val;
                            else if (key == "depth") op.indent.depth = yamlReal("depth", val);
                            else if (key == "r1") op.indent.r1 = yamlReal("r1", val);
                            else if (key == "r2") op.indent.r2 = yamlReal("r2", val);
                            else if (key == "bottom_ratio") op.indent.bottomRatio = yamlReal("bottom_ratio", val);
                            else if (key == "stress") op.indent.stress = yamlBool(key, val, op.indent.stress);
                            else if (key == "shell_thickness") op.indent.shellThickness = yamlReal("shell_thickness", val);
                            else if (key == "shape") {
                                inShapeSection = true;
                                inPointsList = false;
                            }
                            else if (inShapeSection && key == "type") op.indent.shapeType = val;
                            else if (inShapeSection && key == "points") {
                                inPointsList = true;
                                pointsKeyIndent = indent;
                            }
                        } else if (op.type == AssemblyOperation::FORMSTRAIN) {
                            if (key == "shell_thickness") op.formstrain.shellThickness = yamlReal("shell_thickness", val);
                            else if (key == "min_curvature") op.formstrain.minCurvature = yamlReal("min_curvature", val);
                        } else if (op.type == AssemblyOperation::TET10_CONVERT) {
                            if (key == "elform") op.tet10.elform = yamlInt("elform", val);
                        } else if (op.type == AssemblyOperation::REFINE) {
                            if (key == "ratio") op.refine.ratio = yamlInt("ratio", val);
                        } else if (op.type == AssemblyOperation::ELFORM) {
                            if (key == "target_elform") {
                                // Strip quotes if present
                                if (val.size() >= 2 &&
                                    ((val.front() == '"' && val.back() == '"') ||
                                     (val.front() == '\'' && val.back() == '\''))) {
                                    op.elform.targetElform = val.substr(1, val.size() - 2);
                                } else {
                                    op.elform.targetElform = val;
                                }
                            }
                        } else if (op.type == AssemblyOperation::DISCONNECT) {
                            if (key == "mode") op.disconnect.mode = val;
                            else if (key == "cohesive_part_id") op.disconnect.cohesivePartId = yamlInt("cohesive_part_id", val);
                            else if (key == "failure_strain") op.disconnect.failureStrain = yamlReal("failure_strain", val);
                        } else if (op.type == AssemblyOperation::EXTRACT_SURFACE) {
                            if (key == "face") op.extractSurface.face = stripQuotes(val);
                            else if (key == "output_pid") op.extractSurface.outputPid = yamlInt("output_pid", val);
                            else if (key == "thickness") op.extractSurface.thickness = yamlReal("thickness", val);
                            else if (key == "mid_surface" || key == "midsurface")
                                op.extractSurface.midSurface = yamlBool(key, val, op.extractSurface.midSurface);
                        } else if (op.type == AssemblyOperation::IGA) {
                            if (key == "targets") {
                                inTargetsList = true;
                                inTargetItem = false;
                                targetsKeyIndent = indent;
                            }
                            else if (key == "scan_element_size") op.iga.scanElementSize = yamlRealSeries(key, val);
                            else if (key == "scan_offset") op.iga.scanOffset = yamlRealSeries(key, val);
                        } else if (op.type == AssemblyOperation::WARPAGE) {
                            if (key == "dat_file") op.warpage.datFile = val;
                            else if (key == "plane") op.warpage.plane = val;
                            else if (key == "deflection_axis") op.warpage.deflectionAxis = val;
                            else if (key == "unit") op.warpage.unit = val;
                            else if (key == "mask_value") op.warpage.maskValue = yamlReal("mask_value", val);
                            else if (key == "noise_threshold") op.warpage.noiseThreshold = yamlReal("noise_threshold", val);
                            else if (key == "morph_factor") op.warpage.morphFactor = yamlReal("morph_factor", val);
                            else if (key == "mode") op.warpage.mode = val;
                            else if (key == "finite_strain") {
                                op.warpage.useFiniteStrain = yamlBool(key, val, op.warpage.useFiniteStrain);
                            }
                            else if (key == "outside_behavior") op.warpage.outsideBehavior = val;
                            else if (key == "debug") op.warpage.debug = yamlBool(key, val, op.warpage.debug);
                            else if (key == "debug_prefix") op.warpage.debugPrefix = val;
                            else if (key == "data_bbox") {
                                inDataBboxSection = true;
                                dataBboxIndent = indent;
                                op.warpage.hasDataBbox = true;
                            }
                        } else if (op.type == AssemblyOperation::OFFSET) {
                            if (key == "offset_direction") { if (!val.empty()) op.offset.offsetDirection = val; }   // 비우면 안 적은 것(+normal)
                            else if (key == "thickness") op.offset.thickness = yamlReal("thickness", val);
                            else if (key == "thickness_formula") op.offset.thicknessFormula = val;
                            else if (key == "num_layers") op.offset.numLayers = yamlInt("num_layers", val);
                            else if (key == "use_local_normals") op.offset.useLocalNormals = yamlBool(key, val, op.offset.useLocalNormals);
                            // Region selection
                            else if (key == "bbox_xmin") { op.offset.region.useBoundingBox = true; op.offset.region.xMin = yamlReal("bbox_xmin", val); }
                            else if (key == "bbox_xmax") { op.offset.region.useBoundingBox = true; op.offset.region.xMax = yamlReal("bbox_xmax", val); }
                            else if (key == "bbox_ymin") { op.offset.region.useBoundingBox = true; op.offset.region.yMin = yamlReal("bbox_ymin", val); }
                            else if (key == "bbox_ymax") { op.offset.region.useBoundingBox = true; op.offset.region.yMax = yamlReal("bbox_ymax", val); }
                            else if (key == "bbox_zmin") { op.offset.region.useBoundingBox = true; op.offset.region.zMin = yamlReal("bbox_zmin", val); }
                            else if (key == "bbox_zmax") { op.offset.region.useBoundingBox = true; op.offset.region.zMax = yamlReal("bbox_zmax", val); }
                            else if (key == "node_id_min") op.offset.region.nodeIdMin = yamlInt("node_id_min", val);
                            else if (key == "node_id_max") op.offset.region.nodeIdMax = yamlInt("node_id_max", val);
                            else if (key == "element_id_min") op.offset.region.elementIdMin = yamlInt("element_id_min", val);
                            else if (key == "element_id_max") op.offset.region.elementIdMax = yamlInt("element_id_max", val);
                            else if (key == "element_type") op.offset.elementType = val;
                            else if (key == "connection_mode") op.offset.connectionMode = val;
                            else if (key == "czm_part_id") op.offset.czmPartId = yamlInt("czm_part_id", val);
                            else if (key == "czm_mid") op.offset.czmMid = yamlInt("czm_mid", val);
                            else if (key == "prestress_mode") op.offset.prestressMode = val;
                            else if (key == "inner_offset") op.offset.innerOffset = yamlReal("inner_offset", val);
                            else if (key == "outer_offset") op.offset.outerOffset = yamlReal("outer_offset", val);
                            else if (key == "new_pid") op.offset.newPid = yamlInt("new_pid", val);
                            else if (key == "new_secid") op.offset.newSecid = yamlInt("new_secid", val);
                            else if (key == "new_mid") op.offset.newMid = yamlInt("new_mid", val);
                            else if (key == "part_title") op.offset.partTitle = val;
                            else if (key == "shell_thickness") op.offset.shellThickness = yamlReal("shell_thickness", val);
                            else if (key == "shell_offset") op.offset.shellOffset = yamlReal("shell_offset", val);
                            else if (key == "material_card") {
                                op.offset.materialCard = readCardValue("material_card", opRawVal, keyCol, li,
                                                                       MaterialCardTarget::OFFSET);
                            }
                            else if (key == "czm_material_card") {
                                op.offset.czmMaterialCard = readCardValue("czm_material_card", opRawVal, keyCol, li,
                                                                          MaterialCardTarget::OFFSET_CZM);
                            }
                            else if (key == "material_cards") {
                                // Array of material cards
                                inMaterialCardsList = true;
                                materialCardsKeyIndent = indent;
                                materialCardsOps.push_back(config.operations.size() - 1);
                            }
                        } else if (op.type == AssemblyOperation::MATSWAP) {
                            auto parseIntList = [&](const std::string& raw, std::vector<int>& out) {
                                std::string lv = raw;
                                if (!lv.empty() && lv.front() == '[') lv = lv.substr(1);
                                if (!lv.empty() && lv.back() == ']') lv.pop_back();
                                std::istringstream ss(lv);
                                std::string tok;
                                while (std::getline(ss, tok, ',')) {
                                    std::string t = trim(tok);
                                    if (!t.empty()) out.push_back(yamlInt(key, t));
                                }
                            };
                            if (key == "bundle") {
                                op.matswap.bundleFile = val;
                            } else if (key == "pid") {
                                op.matswap.pids = { yamlInt("pid", val) };
                            } else if (key == "pids") {
                                parseIntList(val, op.matswap.pids);
                            } else if (key == "mid") {
                                op.matswap.mids = { yamlInt("mid", val) };
                            } else if (key == "mids") {
                                parseIntList(val, op.matswap.mids);
                            } else if (key == "swap_all") {
                                op.matswap.swapAll = yamlBool(key, val, op.matswap.swapAll);
                            }
                        } else if (op.type == AssemblyOperation::LOAD) {
                            if (key == "loads") {
                                inLoadCasesList = true;
                                loadCasesKeyIndent = indent;
                            }
                        } else if (op.type == AssemblyOperation::CONTACT) {
                            if (key == "contacts" || key == "actions") {
                                inContactActionsList = true;
                                contactActionsKeyIndent = indent;
                            }
                        } else if (op.type == AssemblyOperation::BOUNDARY) {
                            if (key == "boundaries") {
                                inBoundaryList = true;
                                boundaryListKeyIndent = indent;
                            }
                        } else if (op.type == AssemblyOperation::RBE) {
                            if (key == "constraints" || key == "rbe") {
                                inRbeList = true;
                                rbeListKeyIndent = indent;
                            }
                        } else if (op.type == AssemblyOperation::WRAP) {
                            if (key == "target_pid") {
                                if (!val.empty() && val.front() == '[') {
                                    // Parse bracket list [10, 11, 12]
                                    std::string inner = val.substr(1, val.size() - 2);
                                    std::istringstream iss(inner);
                                    std::string tok;
                                    while (std::getline(iss, tok, ',')) {
                                        op.wrap.targetPids.push_back(yamlInt("target_pid", trim(tok)));
                                    }
                                } else {
                                    op.wrap.targetPids.push_back(yamlInt("target_pid", val));
                                }
                            } else if (key == "axis") {
                                op.wrap.axis = val;
                            } else if (key == "tension") {
                                op.wrap.tension = yamlReal("tension", val);
                            } else if (key == "center") {   // 괄호 목록 꼴로 수 둘(사용자 결정 Q5 — 그 밖은 rc 1 · 예전엔 말없이 자동 중심)
                                const std::vector<double> c = yamlRealList("center", val, 2);
                                op.wrap.centerA = c[0];
                                op.wrap.centerB = c[1];
                                op.wrap.autoCenter = false;
                            }
                        } else if (op.type == AssemblyOperation::UPDATE) {
                            if (key == "dynain") {
                                op.update.dynainFile = val;
                            }
                        } else if (op.type == AssemblyOperation::GENERATE) {
                            auto& g = op.generate;
                            if      (key == "shape")      g.shape     = val;
                            else if (key == "lx")         g.lx        = yamlReal("lx", val);
                            else if (key == "ly")         g.ly        = yamlReal("ly", val);
                            else if (key == "lz")         g.lz        = yamlReal("lz", val);
                            else if (key == "nx")         g.nx        = yamlInt("nx", val);
                            else if (key == "ny")         g.ny        = yamlInt("ny", val);
                            else if (key == "nz")         g.nz        = yamlInt("nz", val);
                            else if (key == "rho")        g.rho       = yamlReal("rho", val);
                            else if (key == "E")          g.E         = yamlReal("E", val);
                            else if (key == "nu")         g.nu        = yamlReal("nu", val);
                            else if (key == "mid")        g.mid       = yamlInt("mid", val);
                            else if (key == "secid")      g.secid     = yamlInt("secid", val);
                            else if (key == "pid")        g.pid       = yamlInt("pid", val);
                            else if (key == "part_title") g.partTitle = val;
                        } else if (op.type == AssemblyOperation::CONTROL) {
                            auto& ct = op.control;
                            if      (key == "endtime") { ct.endtime = yamlReal("endtime", val); }
                            else if (key == "tssfac")  { ct.tssfac  = yamlReal("tssfac", val); }
                            else if (key == "dt2ms")   { ct.dt2ms   = yamlReal("dt2ms", val); ct.setDt2ms = true; }
                            else if (key == "hgen")    { ct.hgen    = yamlInt("hgen", val); }
                            else if (key == "rwen")    { ct.rwen    = yamlInt("rwen", val); }
                            else if (key == "slnten")  { ct.slnten  = yamlInt("slnten", val); }
                            else if (key == "rylen")   { ct.rylen   = yamlInt("rylen", val); }
                            else if (key == "ihq")     { ct.ihq     = yamlInt("ihq", val); }
                            else if (key == "qh")      { ct.qh      = yamlReal("qh", val); ct.qhGiven = true; }
                            else if (key == "q1")      { ct.q1      = yamlReal("q1", val); }
                            else if (key == "q2")      { ct.q2      = yamlReal("q2", val); }
                            else if (key == "bulk_type") { ct.bulkType = yamlInt("bulk_type", val); }
                            else if (key == "energy") {
                                // shorthand: energy: true → hgen=rwen=2, slnten=rylen=1
                                if (yamlBool(key, val, false)) {
                                    ct.hgen = 2; ct.rwen = 2; ct.slnten = 1; ct.rylen = 1;
                                }
                            }
                        } else if (op.type == AssemblyOperation::DATABASE) {
                            if (key == "preset") {
                                op.database.preset = val;
                            } else if (key == "dt") {
                                op.database.dt = yamlReal("dt", val);
                            } else if (key == "dt_plot") {
                                op.database.dtPlot = yamlReal("dt_plot", val);
                            } else if (key == "dt_thdt") {
                                op.database.dtThdt = yamlReal("dt_thdt", val);
                            } else if (key == "dt_dump") {
                                op.database.dtDump = yamlReal("dt_dump", val);
                            } else if (key == "extent") {
                                op.database.extentBinary = yamlBool(key, val, op.database.extentBinary);
                            } else if (key == "neiph") {
                                op.database.neiph = yamlInt("neiph", val);
                            }
                        } else if (op.type == AssemblyOperation::FILLET) {
                            if (key == "target_pid") {
                                op.fillet.targetPid = yamlInt("target_pid", val);
                            } else if (key == "radius") {
                                op.fillet.radius = yamlReal("radius", val);
                            } else if (key == "face") {
                                // Single face: face: z_max
                                op.fillet.faces.clear();
                                op.fillet.faces.push_back(val);
                            } else if (key == "faces") {
                                // Inline list: faces: [z_max, z_min]
                                op.fillet.faces.clear();
                                std::string list = val;
                                // Strip brackets
                                if (!list.empty() && list.front() == '[') list = list.substr(1);
                                if (!list.empty() && list.back()  == ']') list.pop_back();
                                // 칸은 따옴표 밖 쉼표에서만 가르고 따옴표를 푼다(공통 규칙 — 예전엔 "['z_max']" 의 따옴표가 남았다 · 2026-12-03)
                                for (const std::string& tok : yamlFlowListItems(list))
                                    if (!tok.empty()) op.fillet.faces.push_back(tok);
                            } else if (key == "angle_min") {
                                op.fillet.angleMin = yamlReal("angle_min", val);
                            } else if (key == "angle_max") {
                                op.fillet.angleMax = yamlReal("angle_max", val);
                            } else if (key == "fix_jacobian") {
                                op.fillet.fixJacobian = yamlBool(key, val, op.fillet.fixJacobian);
                            } else if (key == "smooth_iter") {
                                op.fillet.smoothIter = yamlInt("smooth_iter", val);
                            }
                        } else if (op.type == AssemblyOperation::MATDB) {
                            if (key == "database") {
                                op.matdb.databasePath = val;
                            } else if (key == "mat_type") {
                                op.matdb.globalMatType = val;
                            } else if (key == "thermal") {
                                op.matdb.globalThermal = yamlBool(key, val, op.matdb.globalThermal);
                            } else if (key == "damping_alpha_scale") {
                                op.matdb.dampingAlphaScale = yamlReal("damping_alpha_scale", val);
                            } else if (key == "damping_alpha_floor") {
                                op.matdb.dampingAlphaFloor = yamlReal("damping_alpha_floor", val);
                            } else if (key == "damping_apply_to_all_parts") {
                                op.matdb.dampingApplyToAllParts =
                                    yamlBool(key, val, op.matdb.dampingApplyToAllParts);
                            } else if (key == "damping_target_freq_hz" ||
                                       key == "damping_freq_hz") {
                                op.matdb.dampingTargetFreqHz = yamlReal(key, val);
                            } else if (key == "damping_preset") {
                                op.matdb.dampingPreset = val;
                            } else if (key == "materials") {
                                inMatdbRulesList = true;
                                matdbRulesKeyIndent = indent;
                            }
                        } else if (op.type == AssemblyOperation::CNRB2SOLID) {
                            if      (key == "E")                   op.cnrb2solid.E               = yamlReal("E", val);
                            else if (key == "PR" || key == "pr")   op.cnrb2solid.PR              = yamlReal(key, val);
                            else if (key == "RHO" || key == "rho") op.cnrb2solid.RHO             = yamlReal(key, val);
                            else if (key == "radius_scale")        op.cnrb2solid.radiusScale     = yamlReal("radius_scale", val);
                            else if (key == "num_circum_nodes")    op.cnrb2solid.numCircumNodes  = yamlInt("num_circum_nodes", val);
                            else if (key == "inner_radius_ratio")  op.cnrb2solid.innerRadiusRatio = yamlReal("inner_radius_ratio", val);
                            else if (key == "axis_direction")      op.cnrb2solid.axisDirection   = val;
                            else if (key == "z_tolerance")         op.cnrb2solid.zTolerance      = yamlReal("z_tolerance", val);
                            else if (key == "r_tolerance")         op.cnrb2solid.rTolerance      = yamlReal("r_tolerance", val);
                            else if (key == "head_offset_r")       op.cnrb2solid.headOffsetR     = yamlReal("head_offset_r", val);
                            else if (key == "head_thickness")      op.cnrb2solid.headThickness   = yamlReal("head_thickness", val);
                            else if (key == "head_position")       op.cnrb2solid.headPosition    = val;
                        } else if (op.type == AssemblyOperation::HFDAMP) {
                            if      (key == "dt_target")   op.hfdamp.dtTarget   = yamlReal("dt_target", val);
                            else if (key == "cdamp")       op.hfdamp.cdamp      = yamlReal("cdamp", val);
                            else if (key == "fhigh_ratio") op.hfdamp.fhighRatio = yamlReal("fhigh_ratio", val);
                            else if (key == "mode")        op.hfdamp.mode       = val;
                            else if (key == "tssfac")      op.hfdamp.tssfac     = yamlReal("tssfac", val);
                        } else if (op.type == AssemblyOperation::SPLIT) {
                            if      (key == "direction")   op.split.direction  = val;
                            else if (key == "divisions")   op.split.divisions  = yamlInt("divisions", val);
                            else if (key == "target_pid") {
                                op.split.targetPid = yamlInt("target_pid", val);
                            }
                        } else if (op.type == AssemblyOperation::MERGE) {
                            if      (key == "direction") {
                                std::string d = val;
                                for (auto& c : d) c = (char)toupper((unsigned char)c);
                                if (d == "X") op.merge.direction = 0;
                                else if (d == "Y") op.merge.direction = 1;
                                else op.merge.direction = 2;
                            }
                            else if (key == "method") {
                                std::string m = val;
                                for (auto& c : m) c = (char)toupper((unsigned char)c);
                                if (m == "VOIGT") op.merge.method = 0;
                                else if (m == "REUSS") op.merge.method = 1;
                                else op.merge.method = 2;
                            }
                            else if (key == "name")    op.merge.name   = val;
                            else if (key == "new_pid") op.merge.newPid = yamlInt("new_pid", val);
                            else if (key == "new_mid") op.merge.newMid = yamlInt("new_mid", val);
                            else if (key == "layers")  op.merge.layers = yamlInt("layers", val);   // 1 보다 작으면 1 로 쓴다(applyMerge — 음수는 그렇게 말한다)
                            else if (key == "tolerance" || key == "tol") op.merge.tolerance = yamlReal(key, val);
                            // 값 검사는 validateOperation 이 한다(restack 과 같은 규칙)
                            else if (key == "pid_refs") {
                                op.pidRefsRaw = val;
                                parsePidRefPolicy(val, op.pidRefs);
                                op.merge.pidRefs = val;     // ModelAssembler 가 읽는 자리
                            }
                        } else if (op.type == AssemblyOperation::STRIP) {
                            if (key == "keywords" && !val.empty() && val[0] == '[') {
                                // Inline array: ["*NODE", "*ELEMENT_SOLID"]
                                std::string inner = val.substr(1);
                                size_t rb = inner.rfind(']');
                                if (rb != std::string::npos) inner = inner.substr(0, rb);
                                // 칸은 따옴표 밖 쉼표에서만 가른다(공통 규칙 · util/YamlComment.h — 예전엔 쉼표마다 갈랐다 · 2026-12-03)
                                for (const std::string& tok : yamlFlowListItems(inner))
                                    if (!tok.empty()) op.strip.keywords.push_back(tok);
                            }
                        } else if (op.type == AssemblyOperation::BATTERY) {
                            if      (key == "config")         op.battery.configFile   = val;
                            else if (key == "output")         op.battery.output        = val;
                            else if (key == "node_id_offset") op.battery.nodeIdOffset  = yamlInt("node_id_offset", val);
                            else if (key == "elem_id_offset") op.battery.elemIdOffset  = yamlInt("elem_id_offset", val);
                            else if (key == "use_include")    op.battery.useInclude    = yamlBool(key, val, op.battery.useInclude);
                        }
                    } catch (const YamlNumberError&) {
                        throw;   // 수 칸을 못 읽으면 rc 1(사용자 결정 Q3) — 예전엔 이 catch 가 먹어 기본값으로 돌았다
                    } catch (...) {}
                }

                // Material cards list items: "        - |"
                // 대시를 키와 같은 열에 쓰는 블록 목록도 YAML 에서 합법이다 — 예전엔 '>' 로 걸러
                // 항목을 통째로 버려 *MAT 이 0개가 되고 층 PART 가 없는 MID 를 가리켰다(D4)
                if (inMaterialCardsList && indent >= materialCardsKeyIndent &&
                    trimmed.size() >= 1 && trimmed[0] == '-' && trimmed.size() >= 2) {
                    // 주석을 떼지 않아 '- |   # 주석' 을 카드 시작으로 못 봤다
                    std::string afterDashRaw = trim(trimmed.substr(1));
                    std::string afterDash = trim(stripComment(afterDashRaw));
                    // 빈 항목 판정은 주석을 떼기 전 기준 — '- # 주석'(주석뿐인 항목)을 카드 시작으로 보면
                    // 다음 '- |' 줄까지 카드 본문으로 들어가 덱에 '- |' 가 그대로 찍힌다
                    // 지시자가 붙은 '- |-' '- |2' 도 같은 블록이다 — 예전엔 '- |' 만 알아봤다
                    YamlBlockHeader itemHdr = yamlParseBlockHeader(afterDash);
                    if (itemHdr.isBlock && itemHdr.folded)
                        throw std::runtime_error(yamlFoldedCardMessage("material_cards"));
                    if (itemHdr.isBlock || afterDashRaw.empty()) {
                        // Start new material card
                        if (!config.operations.empty() &&
                            config.operations.back().type == AssemblyOperation::OFFSET) {
                            config.operations.back().offset.materialCards.push_back("");
                            openCardBlock(itemHdr, MaterialCardTarget::OFFSET_MULTI, indent, li);
                        }
                    }
                }

                // Exit material_cards list when indent decreases
                if (inMaterialCardsList && indent < materialCardsKeyIndent) {
                    inMaterialCardsList = false;
                }
            }
        }
        else if (section == Section::MATERIAL) {
            size_t colonPos = trimmed.find(':');
            if (colonPos != std::string::npos) {
                std::string key = trim(trimmed.substr(0, colonPos));
                std::string val = trim(stripComment(trimmed.substr(colonPos + 1)));

                warnKey(materialGuard, key, "material 아래");   // D12
                if (key == "E") config.E = yamlReal("E", val);
                else if (key == "nu") config.nu = yamlReal("nu", val);
            }
        }
    }

    // 파일 끝에서 끝난 블록도 chomping 을 적용한다 — 안 하면 마지막 층 카드만 끝 빈 줄이 남았다
    if (materialCardTarget != MaterialCardTarget::NONE) closeCardBlock();
    if (!cardError.empty()) throw std::runtime_error(cardError);
    closePidBlock();

    // Validate
    if (config.baseModel.empty()) {
        // Allowed if first operation is 'generate'
        bool hasGenerate = !config.operations.empty() &&
                           config.operations[0].type == AssemblyOperation::GENERATE;
        if (!hasGenerate) {
            throw std::runtime_error("base_model not specified in assembly config");
        }
    }
    if (config.output.empty()) {
        throw std::runtime_error("output not specified in assembly config");
    }
    if (config.operations.empty()) {
        throw std::runtime_error("No operations defined in assembly config");
    }
    // material_cards 를 줬는데 항목이 하나도 안 읽혔으면 조용히 넘어가지 않는다 — 카드 없이 돌면
    // 층 PART 가 덱에 없는 MID 를 가리켜 LS-DYNA 가 죽는다
    for (size_t idx : materialCardsOps) {
        if (idx < config.operations.size() &&
            config.operations[idx].type == AssemblyOperation::OFFSET &&
            config.operations[idx].offset.materialCards.empty()) {
            throw std::runtime_error("Operation " + std::to_string(idx + 1) +
                " (offset): material_cards has no '- |' block items");
        }
    }

    // iga target_pids: 타겟 하나를 PID 마다 복제해 펼친다 (v1.3.1 동작 — PID 별 bbox, 나머지 설정 동일).
    // 리팩터링 때 파싱·펼침이 빠져 examples/iga/iga_multipid.yaml 이 'requires either target_pid' 로 실패했다.
    for (size_t i = 0; i < config.operations.size(); ++i) {
        auto& op = config.operations[i];
        if (op.type != AssemblyOperation::IGA) continue;
        // 항목 바로 아래의 target_pid(s) 는 제 파트를 안 적은 targets[] 항목이 받는다(2026-12-22) — 두 곳에 다 적으면 어느 쪽인지 정하지 않는다
        if (op.iga.targetPid != -1 || !op.iga.targetPids.empty()) {
            for (auto& t : op.iga.targets) {
                if (t.targetPid > 0 || !t.targetPids.empty() || !t.targetName.empty())
                    throw std::runtime_error("Operation " + std::to_string(i + 1) + " (iga): 파트를 항목 바로 아래(target_pid · target_pids)와 "
                                             "targets[] 안에 함께 적었다 — 한 곳에만 적어라");
                if (!op.iga.targetPids.empty()) t.targetPids = op.iga.targetPids;
                else if (op.iga.targetPid == 0) t.targetName = "*";   // all
                else t.targetPid = op.iga.targetPid;
            }
        }
        std::vector<IGATargetConfig> expanded;
        for (const auto& t : op.iga.targets) {
            if (t.targetPids.empty()) { expanded.push_back(t); continue; }
            for (size_t k = 0; k < t.targetPids.size(); ++k) {
                const int pid = t.targetPids[k];
                if (std::find(t.targetPids.begin(), t.targetPids.begin() + k, pid) != t.targetPids.begin() + k) continue;   // 겹친 번호는 한 번
                IGATargetConfig one = t;
                one.targetPid = pid;
                one.targetPids.clear();
                expanded.push_back(one);
            }
        }
        op.iga.targets = std::move(expanded);
    }

    // YAML '|' 블록은 끝 빈 줄을 버린다(clip). 마지막 층 카드 뒤 빈 줄이 남아 같은 라벨·같은 내용 카드가
    // "다른 카드"로 판정돼 MID 가 따로 발급됐다(examples/assemble_display/gen_al_box.yaml 의 PSA7).
    auto clipBlock = [](std::string& s) {
        while (!s.empty() && s.back() == '\n') s.pop_back();
    };
    for (auto& op : config.operations) {
        if (op.type == AssemblyOperation::RESTACK) {
            for (auto& layer : op.restack.layers) clipBlock(layer.materialCard);
        } else if (op.type == AssemblyOperation::OFFSET) {
            clipBlock(op.offset.materialCard);
            clipBlock(op.offset.czmMaterialCard);
            for (auto& c : op.offset.materialCards) clipBlock(c);
        }
    }

    // ★파트마다 편다(perPart · 2026-12-22) — 처리 루프 · deck_variants 가 처리를 하나씩 도는 대로 돌면 된다. 값 검사는 항목마다 한 번(편 것끼리는
    //   파트 번호만 다르다)이고 오류 글의 번호는 설정에 적은 차례다
    std::vector<AssemblyOperation> perPartOps;
    for (size_t i = 0; i < config.operations.size(); ++i) {
        std::vector<AssemblyOperation> one;
        try { one = perPart(config.operations[i]); }
        catch (const std::exception& e) { throw std::runtime_error("Operation " + std::to_string(i + 1) + ": " + e.what()); }
        validateOperation(one.front(), i);
        for (auto& o : one) { o.item = i + 1; perPartOps.push_back(std::move(o)); }
    }
    config.operations = std::move(perPartOps);
}

// 오퍼레이션 값 검증 — assemble 과 단독 명령(bend·indent·offset·restack·iga 등)이 같은 규칙을 쓴다.
// 단독 명령은 검증 없이 적용 함수로 넘겨 bend(source 누락)는 SIGSEGV, indent(points·r1/r2 누락)는 abort 했다.
// target_pid · target_pids 값 — 예전엔 이 읽기가 위 operations[] 항목 안에만 있어 단독 bend · formstrain · refine · elform 은 target_pid 를
//   std::stoi 하나로 읽고 target_pids 는 말없이 버렸다(목록 「[1, 2]」 는 stoi 가 실패해 0 = 모든 파트). 2026-12-03 부터 둘이 이 함수를 쓴다
void AssemblyConfigReader::parsePidValue(const std::string& val, const std::function<void(int)>& setSingle,
                                         const std::function<void(int)>& pushMulti) {
    // ★2026-12-04(리뷰 6 · 9) — 칸마다 따옴표를 푼다('2' 는 2 · '2-3' 은 범위 · PyYAML 은 수 같은 글자를 따옴표로 쓴다). 예전엔 칸을 쉼표로만
    //   갈라 "'2'" 를 stoi 하다 던졌고, 부르는 쪽 catch(...) 가 먹어 목록이 빈 채 0(모든 파트)이 됐다. 이제 파트 번호로 못 읽는 칸은
    //   그 칸을 대고 던진다 — 부르는 쪽이 rc 1 로 멈춘다. 빈 값은 키를 안 준 것(손대지 않는다 · 블록 목록은 부르는 쪽이 따로 읽는다),
    //   빈 목록 [] 은 고른 파트가 없다는 뜻이라 던진다(모든 파트로 떨어지지 않는다 — surfmesh pids 와 같은 규칙)
    const std::string v = KooRemapper::yamlTrimEdges(val);
    std::string vl = v;
    for (auto& c : vl) c = (char)tolower((unsigned char)c);
    if (v.empty()) return;

    // 정수 하나(앞 부호 허용) — 「2abc」 같은 앞부분만 수인 값도 받지 않는다
    auto toInt = [](const std::string& t, const std::string& whole) -> int {
        size_t i = (!t.empty() && (t[0] == '-' || t[0] == '+')) ? 1 : 0;
        if (i >= t.size()) throw std::runtime_error("'" + whole + "' 을 파트 번호로 읽지 못했다");
        for (size_t k = i; k < t.size(); ++k)
            if (!std::isdigit((unsigned char)t[k])) throw std::runtime_error("'" + whole + "' 을 파트 번호로 읽지 못했다");
        try { return std::stoi(t); } catch (...) { throw std::runtime_error("'" + whole + "' 은 파트 번호 범위를 넘는다"); }
    };
    // 칸 하나 — 'N' · 'N-M'(따옴표째여도)
    auto expandToken = [&](const std::string& rawTok, std::vector<int>& out) {
        const std::string s = KooRemapper::yamlTrimEdges(KooRemapper::yamlDecodeQuotedScalar(KooRemapper::yamlTrimEdges(rawTok)));
        if (s.empty()) throw std::runtime_error("빈 칸이 있다");
        size_t dash = s.find('-', s[0] == '-' ? 1 : 0);
        if (dash != std::string::npos && dash > 0 && dash < s.size() - 1) {
            int lo = toInt(KooRemapper::yamlTrimEdges(s.substr(0, dash)), s);
            int hi = toInt(KooRemapper::yamlTrimEdges(s.substr(dash + 1)), s);
            if (lo > hi) std::swap(lo, hi);
            for (int p = lo; p <= hi; ++p) out.push_back(p);
        } else {
            out.push_back(toInt(s, s));
        }
    };

    // ★파트 번호는 1 이상(2026-12-22 · 「없는 파트 번호 — 모두 멈춘다」) — 예전엔 「target_pid: -5」 가 tet10 · refine · split · elform … 에서 모든 파트가 되고
    //   (rc 0) 목록의 -5 · 0 을 말없이 건너뛰었다. 값 하나로 적은 0 만 「모든 파트」 다
    auto mustBePart = [](const std::vector<int>& pids) {
        for (int pid : pids)
            if (pid <= 0) throw std::runtime_error("파트 목록의 " + std::to_string(pid) + " 은 파트 번호가 아니다(1 이상)");
    };

    if (vl == "all") {
        setSingle(0);  // 0 = all
    } else if (v.front() == '[') {
        // List: [1, 2, 3] or [1-3, 5, 7-9] · ['2', '3-4']
        if (v.back() != ']') throw std::runtime_error("목록의 ']' 가 없다: " + v);
        std::vector<std::string> items = KooRemapper::yamlFlowListItems(v.substr(1, v.size() - 2));
        while (!items.empty() && KooRemapper::yamlTrimEdges(items.back()).empty()) items.pop_back();   // 끝 쉼표
        if (items.empty()) throw std::runtime_error("빈 목록 [] — 고른 파트가 없다(키를 빼면 모든 파트)");
        bool first = true;
        for (const auto& tok : items) {
            std::vector<int> pids;
            expandToken(tok, pids);
            mustBePart(pids);
            for (int pid : pids) {
                if (first) { setSingle(-1); first = false; }
                pushMulti(pid);
            }
        }
    } else {
        // Single value or range: "3" or "1-5"
        std::vector<int> pids;
        expandToken(v, pids);
        if (pids.size() == 1) {
            if (pids[0] < 0) throw std::runtime_error(std::to_string(pids[0]) + " 은 파트 번호가 아니다(1 이상 · 0 = 모든 파트)");
            setSingle(pids[0]);
        } else {
            mustBePart(pids);
            setSingle(-1);
            for (int pid : pids) pushMulti(pid);
        }
    }
}

void AssemblyConfigReader::validateOperation(const AssemblyOperation& op, size_t i) {
    // pid_refs — 허용값 밖은 조용히 기본값(strict)으로 떨어지지 않게 값을 찍고 거부한다(D1).
    // restack·merge 두 op 만 읽는 키라 그 두 파서만 원문을 채운다.
    if (!op.pidRefsRaw.empty()) {
        PidRefPolicy parsed;
        if (!parsePidRefPolicy(op.pidRefsRaw, parsed))
            throw std::runtime_error("Operation " + std::to_string(i+1) +
                ": invalid pid_refs '" + op.pidRefsRaw + "' (must be one of strict, warn)");
    }
    if (op.type == AssemblyOperation::REPLACE) {
        if (op.replace.targetPid <= 0)
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": missing target_pid");
        if (op.replace.detailFlat.empty())
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": missing detail_flat");
        if (op.replace.shellBent.empty() && op.replace.simpleBent.empty())
            throw std::runtime_error("Operation " + std::to_string(i+1) +
                ": replace requires either shell_bent (QUAD4 shell) or simple_bent (3D HEX8, auto-extracted)");
        if (!op.replace.shellBent.empty() && !op.replace.simpleBent.empty())
            throw std::runtime_error("Operation " + std::to_string(i+1) +
                ": replace cannot use both shell_bent and simple_bent — choose one");
    } else if (op.type == AssemblyOperation::SQUEEZE) {
        if (op.squeeze.targetPid <= 0)
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": missing target_pid");
    } else if (op.type == AssemblyOperation::RESTACK) {
        if (op.restack.targetPid <= 0)
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": missing target_pid");
        if (op.restack.layers.empty())
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": no layers defined for restack");
        // 지원하지 않는 direction 은 조용히 auto 로 떨어져 엉뚱한 축으로 쌓였다 — 허용값을 찍고 거부한다(D1).
        // 부호 표기(+z 등)는 help 가 안내하는 값이므로 허용한다.
        {
            const std::string& d = op.restack.direction;
            if (d != "auto" && d != "x" && d != "y" && d != "z" &&
                d != "+x" && d != "-x" && d != "+y" && d != "-y" && d != "+z" && d != "-z")
                throw std::runtime_error("Operation " + std::to_string(i+1) +
                    " (restack): invalid direction '" + d +
                    "' (must be one of auto, x, y, z, +x, -x, +y, -y, +z, -z)");
        }
        // 사용자가 준 PID 는 여기서 모양만 본다(이미 쓰는 번호인지는 모델을 읽는 applyRestack 이 본다).
        if (op.restack.pidStart < 0)
            throw std::runtime_error("Operation " + std::to_string(i+1) +
                " (restack): pid_start must be a positive part ID");
        {
            std::set<int> seenLayerPids;
            for (size_t j = 0; j < op.restack.layers.size(); ++j) {
                int lp = op.restack.layers[j].pid;
                if (lp < 0)
                    throw std::runtime_error("Operation " + std::to_string(i+1) +
                        " (restack): layer " + std::to_string(j+1) +
                        " pid must be a positive part ID");
                if (lp > 0 && !seenLayerPids.insert(lp).second)
                    throw std::runtime_error("Operation " + std::to_string(i+1) +
                        " (restack): layer " + std::to_string(j+1) +
                        " pid " + std::to_string(lp) + " is used by another layer");
            }
        }
        for (size_t j = 0; j < op.restack.layers.size(); ++j) {
            // nan 은 '<= 0' 도 '> 0' 도 아니어서 그대로 통과해 좌표가 nan 인 덱이 됐다(D7)
            if (!std::isfinite(op.restack.layers[j].thickness) || op.restack.layers[j].thickness <= 0)
                throw std::runtime_error("Operation " + std::to_string(i+1) +
                    ": layer " + std::to_string(j+1) + " has invalid thickness");
            if (op.restack.layers[j].materialCard.empty())
                throw std::runtime_error("Operation " + std::to_string(i+1) +
                    ": layer " + std::to_string(j+1) + " has no material_card");
            // 카드로 볼 수 없는 값은 조용히 넘기지 않는다 — MID 를 쓸 자리가 없으면 *PART 의 mid 가
            // 0 으로 찍히고 2층부터 카드가 '이미 씀' 으로 버려진다
            {
                std::string why;
                if (!yamlCardLooksUsable(op.restack.layers[j].materialCard, why))
                    throw std::runtime_error("Operation " + std::to_string(i+1) +
                        ": layer " + std::to_string(j+1) + " material_card " + why);
            }
        }
    } else if (op.type == AssemblyOperation::BEND) {
        if (op.bend.targetPid <= 0 && op.bend.targetPid != 0 && op.bend.targetPids.empty())
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": missing target_pid for bend");
        if (op.bend.plane != "xy" && op.bend.plane != "yz" && op.bend.plane != "zx")
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": invalid plane '" +
                op.bend.plane + "' (must be xy, yz, or zx)");
        if (op.bend.mode != "deform" && op.bend.mode != "stress")
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": invalid mode '" +
                op.bend.mode + "' (must be deform or stress)");
        if (op.bend.source != "dat" && op.bend.source != "dat_pair" && op.bend.source != "formula")
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": invalid source '" +
                op.bend.source + "' (must be dat, dat_pair, or formula)");
        if (op.bend.source == "dat" && op.bend.datFile.empty())
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": dat source requires dat_file");
        if (op.bend.source == "dat_pair") {
            if (op.bend.datTop.empty() || op.bend.datBottom.empty())
                throw std::runtime_error("Operation " + std::to_string(i+1) + ": dat_pair source requires dat_top and dat_bottom");
        }
        if (op.bend.source == "formula" && op.bend.expression.empty())
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": formula source requires expression");
    } else if (op.type == AssemblyOperation::EXTRACT_SURFACE) {
        const std::string& f = op.extractSurface.face;
        if (f != "top" && f != "bottom" && f != "all") {
            throw std::runtime_error("Operation " + std::to_string(i+1) +
                " (extract_surface): face must be one of top, bottom, all (got '" + f + "')");
        }
    } else if (op.type == AssemblyOperation::IGA) {
        if (op.iga.targets.empty())
            throw std::runtime_error("Operation " + std::to_string(i+1) + ": no targets defined for iga");
        for (size_t j = 0; j < op.iga.targets.size(); ++j) {
            const auto& tgt = op.iga.targets[j];
            if (tgt.targetPid <= 0 && tgt.targetName.empty())
                throw std::runtime_error("Operation " + std::to_string(i+1) +
                    ": iga target " + std::to_string(j+1) +
                    " requires either target_pid or target_name");
            if (tgt.elementSize <= 0)
                throw std::runtime_error("Operation " + std::to_string(i+1) +
                    ": iga target " + std::to_string(j+1) + " element_size must be positive");
        }
        // 격자 후보 — 크기 × 여백. 축마다 다른 크기 · 배율로 잡는 여백은 후보의 값과 어느 쪽이 이기는지 정하지 않는다
        const std::string scanAt = "Operation " + std::to_string(i+1) + ": iga ";
        const auto& sizes = op.iga.scanElementSize;
        const auto& offs = op.iga.scanOffset;
        if (std::any_of(sizes.begin(), sizes.end(), [](double v) { return !(v > 0); }))
            throw std::runtime_error(scanAt + "scan_element_size 는 0 보다 큰 수여야 한다");
        if (std::any_of(offs.begin(), offs.end(), [](double v) { return !(v >= 0); }))
            throw std::runtime_error(scanAt + "scan_offset 은 0 이상이어야 한다");
        if (std::max<size_t>(sizes.size(), 1) * std::max<size_t>(offs.size(), 1) > 99)
            throw std::runtime_error(scanAt + "격자 후보가 99 벌을 넘는다 — scan_element_size 와 scan_offset 의 짝을 줄이십시오");
        for (const auto& t : op.iga.targets) {
            if (!sizes.empty() && (t.elementSizeR > 0 || t.elementSizeS > 0 || t.elementSizeT > 0))
                throw std::runtime_error(scanAt + "scan_element_size 와 element_size_r · _s · _t 를 함께 쓸 수 없다");
            if (!offs.empty() && (t.bboxScale > 0 || t.bboxScaleR > 0 || t.bboxScaleS > 0 || t.bboxScaleT > 0))
                throw std::runtime_error(scanAt + "scan_offset 과 bbox_scale 을 함께 쓸 수 없다");
        }
    } else if (op.type == AssemblyOperation::WARPAGE) {
        std::string pfx = "Operation " + std::to_string(i+1) + " (warpage): ";
        // target_pid 하나 또는 target_pids 목록(그 파트들을 한 판으로 — 2026-12-04 · 예전엔 목록이면 「missing target_pid」 로 거절했다)
        if (op.warpage.targetPid <= 0 && op.warpage.targetPids.empty())
            throw std::runtime_error(pfx + "missing target_pid");
        if (op.warpage.datFile.empty())
            throw std::runtime_error(pfx + "missing dat_file");
        if (op.warpage.plane != "xy" && op.warpage.plane != "yz" && op.warpage.plane != "zx")
            throw std::runtime_error(pfx + "invalid plane '" + op.warpage.plane + "'");
        if (op.warpage.unit != "um" && op.warpage.unit != "mm" && op.warpage.unit != "m")
            throw std::runtime_error(pfx + "invalid unit '" + op.warpage.unit + "'");
        if (!std::isfinite(op.warpage.morphFactor))
            throw std::runtime_error(pfx + "morph_factor must be a finite number");
        if (op.warpage.morphFactor <= 0.0)
            throw std::runtime_error(pfx + "morph_factor must be positive");
        if (op.warpage.mode != "prestress" && op.warpage.mode != "deform")
            throw std::runtime_error(pfx + "invalid mode '" + op.warpage.mode + "'");
        if (op.warpage.outsideBehavior != "zero" &&
            op.warpage.outsideBehavior != "clamp" &&
            op.warpage.outsideBehavior != "extrapolate")
            throw std::runtime_error(pfx + "invalid outside_behavior '" + op.warpage.outsideBehavior + "'");
        if (op.warpage.hasDataBbox) {
            if (op.warpage.dataBboxXmax <= op.warpage.dataBboxXmin)
                throw std::runtime_error(pfx + "data_bbox: x_max must be > x_min");
            if (op.warpage.dataBboxYmax <= op.warpage.dataBboxYmin)
                throw std::runtime_error(pfx + "data_bbox: y_max must be > y_min");
        }
    } else if (op.type == AssemblyOperation::OFFSET) {
        std::string pfx = "Operation " + std::to_string(i+1) + " (offset): ";

        if (op.offset.sourcePid <= 0)
            throw std::runtime_error(pfx + "source_pid required");

        // Prestress mode validation
        // nan/inf 는 아래 부등호 검사를 모두 통과해 두께·좌표가 nan 인 덱이 됐다(D7)
        if (!std::isfinite(op.offset.thickness) ||
            !std::isfinite(op.offset.innerOffset) || !std::isfinite(op.offset.outerOffset))
            throw std::runtime_error(pfx + "thickness/inner_offset/outer_offset must be finite numbers");

        bool isDualOffset = (op.offset.prestressMode == "dual_offset");
        if (isDualOffset) {
            // Dual offset mode: inner/outer required
            if (op.offset.innerOffset >= 0.0)
                throw std::runtime_error(pfx + "inner_offset must be < 0 (inward)");
            if (op.offset.outerOffset <= 0.0)
                throw std::runtime_error(pfx + "outer_offset must be > 0 (outward)");
            if (op.offset.innerOffset >= op.offset.outerOffset)
                throw std::runtime_error(pfx + "inner_offset must be < outer_offset");
        } else {
            // Normal mode: thickness required (thickness_formula 가 있으면 수식이 두께를 준다 — 카탈로그 안내·예전 단독 offset 동작)
            if (op.offset.thickness <= 0.0 && op.offset.thicknessFormula.empty())
                throw std::runtime_error(pfx + "thickness must be > 0 (or give thickness_formula)");
        }

        if (op.offset.numLayers < 1)
            throw std::runtime_error(pfx + "num_layers must be >= 1");

        std::string etype = op.offset.elementType;
        if (etype != "solid" && etype != "tshell" && etype != "shell")
            throw std::runtime_error(pfx + "element_type must be solid|tshell|shell");

        // Connection mode validation
        std::string cmode = op.offset.connectionMode;
        // none 은 단독 offset·help 가 허용하는 값 — assemble 경로만 거부해 같은 YAML 이 명령에 따라 갈렸다
        if (cmode != "tied" && cmode != "czm" && cmode != "contact" && cmode != "none")
            throw std::runtime_error(pfx + "connection_mode must be tied|czm|contact|none");

        // Material card validation
        {   // 카드로 볼 수 없는 값(데이터 줄 없음, *MAT 줄 없음, 키워드 줄이 1열이 아님,
            // _TITLE 인데 제목·데이터 둘 중 하나뿐)은 MID 를 쓸 자리가 없다
            std::string why;
            if (!op.offset.materialCard.empty() && !yamlCardLooksUsable(op.offset.materialCard, why))
                throw std::runtime_error(pfx + "material_card " + why);
            if (!op.offset.czmMaterialCard.empty() && !yamlCardLooksUsable(op.offset.czmMaterialCard, why))
                throw std::runtime_error(pfx + "czm_material_card " + why);
            for (size_t c = 0; c < op.offset.materialCards.size(); ++c)
                if (!yamlCardLooksUsable(op.offset.materialCards[c], why))
                    throw std::runtime_error(pfx + "material_cards[" + std::to_string(c + 1) + "] " + why);
        }
        if (!op.offset.materialCard.empty()) {
            MaterialCardValidator validator;
            auto result = validator.validate(op.offset.materialCard);

            // Print warnings
            for (const auto& warning : result.warnings) {
                std::cout << "[WARN] " << pfx << "material_card: " << warning << "\n";
            }

            // Errors are fatal
            if (!result.errors.empty()) {
                std::string errMsg = pfx + "material_card: ";
                for (const auto& error : result.errors) errMsg += (&error == &result.errors.front() ? "" : " · ") + error;
                throw std::runtime_error(errMsg);
            }
        }

        // CZM material card validation
        if (cmode == "czm" && !op.offset.czmMaterialCard.empty()) {
            MaterialCardValidator validator;
            auto result = validator.validate(op.offset.czmMaterialCard);

            // Print warnings
            for (const auto& warning : result.warnings) {
                std::cout << "[WARN] " << pfx << "czm_material_card: " << warning << "\n";
            }

            // Errors are fatal
            if (!result.errors.empty()) {
                std::string errMsg = pfx + "czm_material_card: ";
                for (const auto& error : result.errors) errMsg += (&error == &result.errors.front() ? "" : " · ") + error;
                throw std::runtime_error(errMsg);
            }
        }

    } else if (op.type == AssemblyOperation::INDENT) {
        std::string pfx = "Operation " + std::to_string(i+1) + " (indent): ";
        if (op.indent.targetPid <= 0)
            throw std::runtime_error(pfx + "missing target_pid");
        if (op.indent.plane != "xy" && op.indent.plane != "yz" && op.indent.plane != "zx")
            throw std::runtime_error(pfx + "invalid plane '" + op.indent.plane + "'");
        std::string dir = op.indent.direction;
        if (dir != "+z" && dir != "-z" && dir != "+x" && dir != "-x" &&
            dir != "+y" && dir != "-y")
            throw std::runtime_error(pfx + "invalid direction '" + dir + "'");
        // nan/inf 는 부등호 검사를 모두 통과해 nan 좌표가 파일에 써졌다(D7)
        if (!std::isfinite(op.indent.depth))
            throw std::runtime_error(pfx + "depth must be a finite number");
        if (op.indent.depth == 0.0)
            throw std::runtime_error(pfx + "depth must be non-zero (positive=indent, negative=emboss)");
        if (!std::isfinite(op.indent.r1) || !std::isfinite(op.indent.r2))
            throw std::runtime_error(pfx + "r1 and r2 must be finite numbers");
        if (op.indent.r1 <= 0.0 || op.indent.r2 <= 0.0)
            throw std::runtime_error(pfx + "r1 and r2 must be positive");
        if (op.indent.shapeType != "polygon" && op.indent.shapeType != "spline")
            throw std::runtime_error(pfx + "invalid shape type '" + op.indent.shapeType + "'");
        if (op.indent.points.size() < 3)
            throw std::runtime_error(pfx + "shape requires at least 3 points");

    } else if (op.type == AssemblyOperation::LOAD) {
        // 단독 load 와 같은 규칙 — 예전엔 assemble 경로에만 검증이 없어 mode: gravity 가
        // 조용히 압력 하중이 되고 select: all 이 select: direction 과 똑같이 돌았다
        std::string pfx = "Operation " + std::to_string(i+1) + " (load): ";
        for (size_t k = 0; k < op.load.loads.size(); ++k) {
            const auto& lc = op.load.loads[k];
            std::string where = pfx + "loads[" + std::to_string(k) + "]: ";
            if (lc.mode != "pressure" && lc.mode != "force" && lc.mode != "normal_pressure")
                throw std::runtime_error(where + "unsupported mode '" + lc.mode +
                    "' (allowed: pressure, force, normal_pressure)");
            if (lc.select != "direction" && lc.select != "set" && lc.select != "tied")
                throw std::runtime_error(where + "unsupported select '" + lc.select +
                    "' (allowed: direction, set, tied)");
        }
    }
}

} // namespace KooRemapper
