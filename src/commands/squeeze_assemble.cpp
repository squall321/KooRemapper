#include "squeeze_assemble.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/DeckScan.h"      // 덧붙이는 자리 — 주 덱의 첫 *END(insertBeforeFirstEnd)
#include "parser/DeckWriter.h"
#include "parser/FoamReference.h"   // 기준 형상 카드가 산출의 메시와 맞나
#include "parser/IncludeScan.h"   // emptyMeshWhy — 빈 메시를 거절하는 까닭 글
#include "parser/IncludeClosure.h" // 인클루드 절점을 옮겨야 하는지(B3)
#include "parser/CardFields.h"    // flagInt — SOLN 칸
#include "parser/CardCut.h"       // cut — 온도 하중의 칸
#include "contact_helpers.h"      // ct_parseSets — 온도 하중이 가리키는 절점 세트
#include "set_members.h"
#include "parser/IdAllocator.h"   // warnGaps · limitWhy — 못 센 인클루드 · 번호 상한
#include "util/YamlComment.h"
#include "relax.h"
#include "kw_util.h"   // kw_real — 값을 지키는 10 칸 글
#include "core/Mesh.h"
#include "parser/KFileReader.h"
#include "parser/KFileWriter.h"
#include "parser/OrthoRotation.h"   // ortho_rot — `_ORTHO` A · D 를 형상과 함께 돌린다(2026-12-04)
#include "parser/DynainWriter.h"
#include "parser/InitialStressCard.h"
#include "squeeze/SqueezeConfig.h"
#include "squeeze/SqueezeConfigReader.h"
#include "assembly/AssemblyConfig.h"
#include "assembly/AssemblyConfigReader.h"
#include "assembly/ModelAssembler.h"
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "util/Timer.h"
#include <iostream>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include <memory>
#include <limits>
#include <algorithm>
#include <set>
#include <unordered_map>
#include <iomanip>
#include <array>
#include <map>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/squeeze]]

using namespace KooRemapper;

// swelling 의 온도 하중(2026-12-23 · 사용자 결정) — 팽창은 온도가 바뀐 만큼만 생기고(α · dT/dt, Vol_II 2-140) 구조 해석은 처음 온도 카드를 읽지
// 않는다(Vol_I 28-115). T = TB + TS · f(t) 이고 기준 온도가 f(0) 이라(33-174) 곡선은 0 에서 시작해야 한다. 쓰지 않으면 why 가 까닭이다
struct sq_SwellRamp { double time = 0.0, hold = 0.0; int lcid = 0; std::string why; };
// 덱의 온도 하중이 swelling 의 것과 부딪히나 — 부딪히면 까닭. 종류 4(*LOAD_THERMAL_VARIABLE…)끼리는 함께 쓸 수 있으므로(Vol_I 33-151) 같은 절점에 걸 때만이다.
// 요소로 거는 꼴과 풀 수 없는 세트는 걸리는 절점을 몰라 부딪힌다고 본다(NSIDEX · BOXID 로 뺀 절점도 세지 않는다)
static std::string sq_thermalClash(const std::vector<const std::vector<std::string>*>& all, const Mesh& mesh, const std::set<int>& nodes) {
    std::vector<SetDef> sets;
    for (const auto* L : all)
        for (auto& s : ct_parseSets(*L))
            if (s.type == "NODE") sets.push_back(std::move(s));
    ct_resolveSetRanges(sets, mesh);
    for (const auto* L : all) {
        const int deckFw = deckFieldWidth(*L);
        for (size_t i = 0; i < L->size(); ++i) {
            if (!KooRemapper::deckscan::isKeywordLine((*L)[i])) continue;
            const std::string kw = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken((*L)[i]));
            if (kw.rfind("*LOAD_THERMAL_", 0) != 0) continue;
            const std::string has = "덱에 온도 하중(" + kw + ")이 이미 있다";
            const bool bySet = kw == "*LOAD_THERMAL_VARIABLE", byNode = kw == "*LOAD_THERMAL_VARIABLE_NODE";
            if (kw.rfind("*LOAD_THERMAL_VARIABLE", 0) != 0) return has + " — 종류가 다른 온도 하중은 함께 쓸 수 없다(Vol_I 33-151)";
            if (!bySet && !byNode) return has + " — 요소로 거는 하중이라 부풀 절점에 걸리는지 모른다";
            size_t card = 0, end = i + 1;
            while (end < L->size() && !KooRemapper::deckscan::isKeywordLine((*L)[end])) ++end;
            while (end > i + 1 && kw_trim((*L)[end - 1]).empty()) --end;   // 끝의 빈 줄은 여백이다
            for (size_t j = i + 1; j < end; ++j) {
                if (cardcut::isCommentLine((*L)[j])) continue;
                if (bySet && card++ % 2 != 0) continue;   // 두 장이 한 벌 — 첫 장의 첫 칸이 NSID
                const auto f = cardcut::cut((*L)[j], kw_cardWidth((*L)[i], deckFw)).f;
                const std::string cell = f.empty() ? std::string() : kw_trim(f[0]);
                int id = 0;
                if (!cell.empty() && !KooRemapper::cards::flagInt(cell, id)) return has + " — " + (bySet ? "절점 세트" : "절점") + " 칸(" + cell + ")을 읽지 못했다";
                if (byNode) {
                    if (nodes.count(id)) return has + " — 부풀 절점 " + std::to_string(id) + " 에 걸려 온도가 겹친다";
                    continue;
                }
                if (id == 0) return has + " — 모든 절점(NSID 0)에 걸려 온도가 겹친다";
                const SetMembers m = ct_setMembers(sets, id, "NODE");
                if (!m.found || !m.resolved) return has + " — 절점 세트 " + std::to_string(id) + " 를 풀지 못해(" + (m.found ? m.why : std::string("덱에 없다")) + ") 부풀 절점에 걸리는지 모른다";
                for (int n : m.ids)
                    if (nodes.count(n)) return has + " — 절점 세트 " + std::to_string(id) + " 가 부풀 절점 " + std::to_string(n) + " 을 담아 온도가 겹친다";
            }
        }
    }
    return std::string();
}

static sq_SwellRamp sq_swellRamp(const SqueezeConfig& config, const std::string& meshFile, const Mesh& mesh, const ConsoleOutput& console) {
    std::vector<std::string> lines;
    {
        std::ifstream f(meshFile);
        KooRemapper::yamlSkipBOM(f);
        for (std::string l; std::getline(f, l);) {
            if (!l.empty() && l.back() == '\r') l.pop_back();
            lines.push_back(l);
        }
    }
    const auto closure = KooRemapper::include_closure::readScan(meshFile, lines);
    lines.resize(KooRemapper::deckscan::firstEndLine(lines));
    std::vector<const std::vector<std::string>*> all{&lines};
    for (const auto& f : closure.files) all.push_back(&f.lines);

    sq_SwellRamp r;
    std::string param;   // ENDTIM 을 매개변수로 적은 덱의 그 칸 — 값은 풀지 않는다
    double endtim = config.relax.enabled && config.relax.endtime > 0 ? config.relax.endtime : 0.0;   // 산출에 이 값의 *CONTROL_TERMINATION 을 쓴다
    for (const auto* L : all) {
        if (const kw_CardSlot s = kw_findCard(*L, "*CONTROL_SOLUTION"); s.line >= 0 && r.why.empty()) {
            const std::string soln = kw_cardCell((*L)[s.line], s.w, 0);
            int n = 0;
            if (!soln.empty() && !KooRemapper::cards::flagInt(soln, n)) r.why = "*CONTROL_SOLUTION 의 SOLN(" + soln + ")을 읽지 못해 온도를 정하는 열 해석이 켜졌는지 모른다";
            else if (n == 1 || n == 2) r.why = "열 해석을 켠 덱이라(*CONTROL_SOLUTION SOLN " + soln + ") 온도는 그 해석이 정한다";
        }
        if (endtim <= 0) endtim = std::max(0.0, kw_readEndtime(*L));
        if (const kw_CardSlot s = kw_findCard(*L, "*CONTROL_TERMINATION"); s.line >= 0 && kw_cardCell((*L)[s.line], s.w, 0).rfind('&', 0) == 0)
            param = kw_cardCell((*L)[s.line], s.w, 0);
    }
    if (r.why.empty()) {
        std::set<int> nodes;   // 부풀 절점
        for (const auto& [eid, e] : mesh.getElements())
            if (std::any_of(config.parts.begin(), config.parts.end(), [&](const PartSqueezeConfig& p) { return p.hasSwelling() && p.pid == e.partId; }))
                mesh.forEachElementNode(e, [&](int nid) { nodes.insert(nid); });
        r.why = sq_thermalClash(all, mesh, nodes);
    }
    if (!r.why.empty()) return r;
    r.time = config.swellingTime > 0 ? config.swellingTime : endtim;
    if (r.time <= 0) {
        r.why = param.empty() ? "온도를 올릴 시간을 모른다 — swelling_time 을 적거나 덱에 *CONTROL_TERMINATION 의 ENDTIM 을 둔다"
                              : "온도를 올릴 시간을 모른다 — ENDTIM 이 매개변수(" + param + ")라 값을 읽지 않는다. swelling_time 을 적는다";
        return r;
    }
    const auto g = [](double v) { std::ostringstream o; o << v; return o.str(); };
    if (endtim > 0 && r.time > endtim)
        console.warning("swelling: swelling_time " + g(r.time) + " 이 해석 종료 시간 " + g(endtim) + " 보다 길다 — 해석이 끝날 때 온도가 " + g(endtim / r.time) + " 까지만 올라 그만큼만 부푼다");
    // 곡선은 범위 밖에서 0 이라(Vol_I 17-100) 끝점을 load 의 기본 곡선처럼 멀리 둔다 — 해석 종료 시간을 못 읽는 덱(매개변수 · ENDCYC 만 · 조각)도
    // 끝까지 1 이다(12-24 — 예전 max(10 × 시간, ENDTIM)은 그런 덱에서 해석 도중에 끝났다)
    r.hold = std::max({1.0e10, 10.0 * r.time, 10.0 * endtim});
    KooRemapper::ids::warnGaps(console, closure, "그 안의 곡선 번호와 겹칠 수 있습니다");
    std::string unknown;
    const std::set<int> curves = ModelAssembler::curveIds(all, unknown);
    const int top = curves.empty() ? 0 : *curves.rbegin();
    if (top == std::numeric_limits<int>::max()) {
        r.why = KooRemapper::ids::limitWhy("곡선 번호", (long long)top + 1);
        return r;
    }
    r.lcid = top + 1;
    if (!unknown.empty()) console.warning("swelling: " + ModelAssembler::curveIdDoubt(unknown, r.lcid, r.lcid));
    return r;
}

int runSqueeze(const std::string& meshFile, const std::string& configFile,
               const std::string& outputPrefixArg, const ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(configFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("squeeze", tabLine));
            return 1;
        }
    }
    Timer timer;
    // <prefix>.k·<prefix>.dynain 을 만든다 — 접두어 끝의 .k 는 다른 명령처럼 뗀다(예전엔 name.k.k)
    std::string outputPrefix = outputPrefixArg;
    if (outputPrefix.size() >= 2 && outputPrefix.substr(outputPrefix.size() - 2) == ".k")
        outputPrefix.resize(outputPrefix.size() - 2);
    // ★쓰기 관문(2026-11-07 · output_guard) — <prefix>.k · <prefix>.dynain 이 메시(그 인클루드까지) · 설정과 같은 파일이면 거절한다
    if (KooRemapper::output_guard::refuse("squeeze", {outputPrefix + ".k", outputPrefix + ".dynain"},
                                        KooRemapper::output_guard::configAndModel(configFile, meshFile), console))
        return 1;
    // squeeze 는 쓴 산출 덱을 되읽어 고쳐 쓴다 — 그 자리가 장치 · FIFO 면 끝나지 않는다(3차 4판 L-19 · `/dev/zero` 실측)
    if (const std::string k = KooRemapper::output_guard::nonRegularWhy(outputPrefix + ".k"); !k.empty()) {
        console.error("[squeeze] 산출 자리 " + outputPrefix + ".k 가 " + k + "다 — squeeze 는 쓴 덱을 되읽어 고쳐 쓰므로 보통 파일이어야 한다(아무 파일도 쓰지 않았다)");
        return 1;
    }

    // Load mesh
    console.info("Loading mesh: " + meshFile);
    KFileReader reader;
    Mesh mesh;
    try {
        mesh = reader.readFile(meshFile);
    } catch (const std::exception& e) {
        console.error("Failed to load mesh: " + std::string(e.what()));
        return 1;
    }
    console.success("Loaded " + std::to_string(mesh.getNodeCount()) + " nodes, " +
                   std::to_string(mesh.getElementCount()) + " elements, " +
                   std::to_string(mesh.getPartCount()) + " parts");
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(mesh); !w.empty()) console.warning(w);
    if (const std::string w = KooRemapper::include_closure::unreadMeshWarning(meshFile); !w.empty()) console.warning(w);
    // 빈 메시는 누를 것이 없다 — 예전엔 rc 0 으로 메시 없는 `.k` · 요소 0 인 `.dynain` 을 썼다(주 덱이 `*INCLUDE` 뿐일 때 · 2026-11-21)
    if (const std::string why = KooRemapper::include_scan::emptyMeshWhy(meshFile, mesh.getNodeCount(), mesh.getElementCount());
        !why.empty()) {
        console.error(why);
        return 1;
    }

    // Read squeeze config
    console.info("Reading squeeze config: " + configFile);
    SqueezeConfigReader configReader;
    SqueezeConfig config;
    try {
        config = configReader.readFile(configFile);
    } catch (const std::exception& e) {
        // 멈추기 전에 모은 모르는 키 경고부터(D12 · 2026-12-04 — 오타가 오류의 까닭인 때가 많다)
        for (const auto& w : configReader.lastWarnings()) console.warning(w);
        console.error("Failed to read config: " + std::string(e.what()));
        return 1;
    }
    console.success("Config: " + std::to_string(config.parts.size()) + " part(s) to squeeze");
    for (const auto& w : config.warnings) console.warning(w);   // D12 — 모르는 키(rc 그대로)
    {   // ★없는 파트 번호면 멈춘다(2026-12-22 · 사용자 결정 「모두 멈춘다」 — 예전엔 「not found in mesh, skipping」 경고 뒤 rc 0)
        std::vector<int> pids;
        for (const auto& pc : config.parts) pids.push_back(pc.pid);
        const std::string why = ModelAssembler::missingPartsWhy("squeeze", pids, meshFile, &mesh);
        if (!why.empty()) { console.error(why); return 1; }
    }

    // ★squeeze 는 솔리드만(2026-12-03 D16 ② 사용자 결정) — 요소가 있는 대상 파트에 솔리드가 하나도 없으면(셸 · 두께 셸뿐) 아무것도 쓰지
    //   않고 rc 1. 예전엔 셸 번호에 *INITIAL_STRESS_SOLID 를 rc 0 으로 썼다(셸뿐인 덱 · 3차 1판 적기만 한 것). 두께 셸
    //   (`*ELEMENT_TSHELL` — 메시엔 육면체로 담긴다)도 솔리드가 아니다. *PART 카드만 있고 요소가 없는 파트는 경고하고 건너뛴다
    //   ★솔리드와 셸 · 두께 셸이 섞인 파트는 솔리드에만 초기 응력을 쓰고 뛴 셸 · 두께 셸 수를 경고 한 줄로(2026-12-03 · 사용자 결정
    //   「솔리드만 쓰고 경고」) — 예전엔 셸 번호에도 *INITIAL_STRESS_SOLID(strain_mode 면 _STRAIN_SOLID)를 썼다. 절점 이동(압축)은 그
    //   파트의 절점 전부 그대로다(셸이 솔리드와 절점을 나누면 따로 움직이면 찢어진다). swelling 파트는 초기 응력을 쓰지 않아 해당 없다
    {
        std::map<int, std::array<size_t, 3>> kinds;   // PID → {솔리드, 셸, 두께 셸}
        for (const auto& [eid, elem] : mesh.getElements()) {
            auto& k = kinds[elem.partId];
            if (elem.type == ElementType::QUAD4) ++k[1];
            else if (mesh.thickShellIds.count(eid)) ++k[2];
            else ++k[0];
        }
        bool bad = false;
        for (const auto& pc : config.parts) {
            auto it = kinds.find(pc.pid);
            if (it == kinds.end()) continue;
            if (it->second[0] > 0) {
                if (!pc.hasSwelling() && it->second[1] + it->second[2] > 0)
                    console.warning("[squeeze] PID " + std::to_string(pc.pid) + " 은 솔리드와 셸이 섞였다 — 솔리드 " +
                                    std::to_string(it->second[0]) + " 개에만 초기 응력을 쓰고 셸 " + std::to_string(it->second[1]) +
                                    " 개 · 두께 셸 " + std::to_string(it->second[2]) + " 개는 뛰었다");
                continue;
            }
            console.error("[squeeze] squeeze 는 솔리드만 — PID " + std::to_string(pc.pid) + " 에 솔리드 요소가 없다(셸 " +
                          std::to_string(it->second[1]) + " · 두께 셸 " + std::to_string(it->second[2]) +
                          ") — 셸 번호에 *INITIAL_STRESS_SOLID 를 쓰지 않는다(아무 파일도 쓰지 않았다)");
            bad = true;
        }
        if (bad) return 1;
    }
    // ★인클루드에만 정의된 절점을 옮겨야 하면 멈춘다(2026-12-19 · 사용자 결정 B3 (가) 「옮기는 op 모두」) — 이 명령은 주 덱만 읽고 쓴다. 예전엔 주 덱에
    //   있는 절점만 눌러 산출을 rc 0 으로 냈다(인클루드 절점은 그 자리에 남아 파트가 찢겼다). 대상 파트 요소가 주 덱에 없는 절점을 가리키면 닫힘
    //   (`include_closure` — assemble 과 같은 읽기)에서 찾아 인클루드에 있으면 거절한다. 이 명령엔 flatten_includes 가 없다 — 펼친 한 파일을 준다
    {
        std::set<int> want;
        for (const auto& pc : config.parts) want.insert(pc.pid);
        std::set<int> missing, present;
        int firstMissEid = 0;
        for (const auto& [eid, elem] : mesh.getElements()) {
            if (!want.count(elem.partId)) continue;
            mesh.forEachElementNode(elem, [&](int nid) {
                if (nid <= 0) return;
                if (mesh.getNode(nid)) { present.insert(nid); return; }
                if (missing.empty() || nid < *missing.begin()) firstMissEid = eid;
                missing.insert(nid);
            });
        }
        // 겹친 번호(검토 결정 Q4 — B4 글) · 인클루드에만 있는 절점(B3 글) — 주 덱만 읽고 쓰는 단독 op 의 공용 관문
        KooRemapper::include_closure::IncludeHit hit;
        const std::string why = KooRemapper::include_closure::mainOnlyNodesRefusal("squeeze", meshFile, present, missing, "닫힘을 펼친 한 파일을 주십시오(strip 의 flatten_includes: true 로 펼친다)", &hit);
        if (!why.empty()) { console.error(why); return 1; }
        // ★어디에도 없는 절점(못 찾은 인클루드 · 따라가지 않은 변형 · 폭이 다른 파일 안일 수 있다)이면 B2 까닭 글로 멈춘다(2026-12-19 · 12차 RD 검토
        //   결정 Q1 (가) 「옮기는 op(squeeze …)도 대상 요소 절점을 지금 자리로 못 찾으면 B2 까닭 글로 rc 1 · 출력 없음」 — assemble 과 같은 글).
        //   예전엔 찾은 절점만 눌러 rc 0 이었다(파트가 찢긴 덱)
        if (!missing.empty()) {
            console.error("squeeze: 대상 요소가 정의되지 않은 절점 " + std::to_string(missing.size()) + " 개를 가리킨다(첫째 절점 " +
                          std::to_string(*missing.begin()) + " · 요소 " + std::to_string(firstMissEid) + ")" +
                          (hit.gaps.empty() ? std::string() : " — " + hit.gaps) + " — 옮길 자리를 짐작하지 않는다. " +
                          (hit.gaps.empty() ? "절점이 다른 파일에 있는 조각 덱이면 그 조각을 담은 주 덱(인클루드 닫힘)을 펼친 한 파일을 주십시오"
                                               "(strip 의 flatten_includes: true 로 펼친다) — " : "") +
                          "출력 파일을 쓰지 않았습니다");
            return 1;
        }
    }

    // Determine material source
    bool hasYamlMaterial = config.hasMaterial();
    // 파트의 재질 — 주 덱 · 인클루드(assemble 과 같은 읽기). 하나라도 못 찾으면 멈춘다(2026-12-23 — 예전엔 덱에 다른 재질이 있으면 그 파트의 응력을 말없이 뺐다)
    std::map<int, MaterialData> partMats;
    std::map<int, std::string> noMat;
    bool anyMat = false;   // 덱(인클루드까지)에 *MAT 정의가 있다 — 못 읽었으면 「재질이 없다」 가 아니라 까닭을 댄다
    if (!hasYamlMaterial && !config.strainMode) {
        std::set<int> need;
        for (const auto& pc : config.parts) if (!pc.hasSwelling()) need.insert(pc.pid);
        if (const std::string bad = ModelAssembler::givenMaterialRefusal("squeeze", config.E, config.nu); !need.empty() && !bad.empty()) { console.error(bad); return 1; }
        partMats = ModelAssembler::partMaterialsOf(meshFile, need, noMat, anyMat);
        ModelAssembler::dropBadPoisson(partMats, noMat);
    }
    bool hasKFileMaterial = (mesh.getMaterialCount() > 0 || anyMat);

    if (hasYamlMaterial) {
        std::ostringstream oss;
        oss << std::scientific << std::setprecision(4);
        oss << "Using YAML material: E=" << config.E << ", nu=" << std::fixed << std::setprecision(4) << config.nu;
        console.info(oss.str());
    } else if (hasKFileMaterial) {
        console.info("Using materials from K-file (per-part)");
    } else if (config.strainMode) {
        console.info("strain_mode: no material needed (*INITIAL_STRAIN_SOLID)");
    } else if (std::all_of(config.parts.begin(), config.parts.end(), [](const PartSqueezeConfig& p) { return p.hasSwelling(); })) {
        // 팽창 파트는 초기 응력을 쓰지 않아 재질을 묻지 않는다(2026-12-26 — 예전엔 *MAT 이 주 덱에 없으면 rc 1 이었다)
        console.info("swelling only: no material needed (*MAT_ADD_THERMAL_EXPANSION)");
    } else {
        console.error("No material specified (required for stress computation)");
        console.info("Add 'material:' section to YAML, include *MAT_ELASTIC in K-file, or set strain_mode: true");
        return 1;
    }
    if (!noMat.empty()) { console.error(ModelAssembler::noMaterialText("squeeze", noMat)); return 1; }

    // Track shared nodes
    std::set<int> allSqueezeNodes;
    int sharedNodeCount = 0;

    // Build part config map for quick lookup
    std::map<int, const PartSqueezeConfig*> partConfigMap;
    for (const auto& pc : config.parts) {
        partConfigMap[pc.pid] = &pc;
    }

    // Process each part
    std::cout << "\n";
    for (const auto& partConfig : config.parts) {
        // Check part exists in mesh
        bool partFound = false;
        for (const auto& [eid, elem] : mesh.getElements()) {
            if (elem.partId == partConfig.pid) {
                partFound = true;
                break;
            }
        }
        if (!partFound) {
            console.warning("Part " + std::to_string(partConfig.pid) + " has no elements in mesh, skipping");
            continue;
        }

        // Collect nodes belonging to this part
        // 2차 솔리드는 중간절점까지 — 코너만 옮기면 중간절점이 제자리에 남아 요소가 찌그러졌다(2026-12-04 · D17 op 사례)
        std::set<int> partNodeIds;
        for (const auto& [eid, elem] : mesh.getElements()) {
            if (elem.partId == partConfig.pid) mesh.forEachElementNode(elem, [&](int nid) { partNodeIds.insert(nid); });
        }

        // Count shared nodes
        for (int nid : partNodeIds) {
            if (allSqueezeNodes.count(nid) > 0) {
                sharedNodeCount++;
            }
        }
        allSqueezeNodes.insert(partNodeIds.begin(), partNodeIds.end());

        // Compute bounding box center (neutral plane)
        double minX = std::numeric_limits<double>::max();
        double minY = std::numeric_limits<double>::max();
        double minZ = std::numeric_limits<double>::max();
        double maxX = std::numeric_limits<double>::lowest();
        double maxY = std::numeric_limits<double>::lowest();
        double maxZ = std::numeric_limits<double>::lowest();

        for (int nid : partNodeIds) {
            const auto* node = mesh.getNode(nid);
            if (!node) continue;
            const auto& p = node->position;
            if (p.x < minX) minX = p.x;
            if (p.y < minY) minY = p.y;
            if (p.z < minZ) minZ = p.z;
            if (p.x > maxX) maxX = p.x;
            if (p.y > maxY) maxY = p.y;
            if (p.z > maxZ) maxZ = p.z;
        }

        double centerX = (minX + maxX) * 0.5;
        double centerY = (minY + maxY) * 0.5;
        double centerZ = (minZ + maxZ) * 0.5;

        // Report
        if (partConfig.hasSwelling()) {
            std::ostringstream oss;
            oss << std::fixed << std::setprecision(4);
            oss << "Part " << partConfig.pid << ": swelling = " << partConfig.swelling
                << " (" << (partConfig.swelling * 100.0) << "%)";
            console.info(oss.str());
        } else {
            std::ostringstream oss;
            oss << std::fixed << std::setprecision(4);
            oss << "Part " << partConfig.pid << ": eps = ("
                << partConfig.eps_x << ", " << partConfig.eps_y << ", " << partConfig.eps_z << ")";
            console.info(oss.str());
        }

        std::ostringstream oss2;
        oss2 << std::fixed << std::setprecision(3);
        oss2 << "  BB: [" << minX << ", " << minY << ", " << minZ << "] to ["
             << maxX << ", " << maxY << ", " << maxZ << "]";
        console.println(oss2.str());
        console.println("  Center: (" + std::to_string(centerX) + ", " +
                        std::to_string(centerY) + ", " + std::to_string(centerZ) + ")");
        console.println("  Nodes: " + std::to_string(partNodeIds.size()));

        // Swelling parts: no node movement (thermal expansion cards inserted later)
        if (partConfig.hasSwelling()) {
            console.println("  Mode: thermal expansion (no node movement)");
            continue;
        }

        // Squeeze nodes: position = center + (pos - center) * (1 + eps)
        for (int nid : partNodeIds) {
            Node* node = mesh.getNode(nid);
            if (!node) continue;
            const auto& p = node->position;

            Vector3D newPos(
                centerX + (p.x - centerX) * (1.0 + partConfig.eps_x),
                centerY + (p.y - centerY) * (1.0 + partConfig.eps_y),
                centerZ + (p.z - centerZ) * (1.0 + partConfig.eps_z)
            );
            node->setMappedPosition(newPos);
        }
    }

    if (sharedNodeCount > 0) {
        console.warning(std::to_string(sharedNodeCount) +
                       " shared nodes detected between squeeze parts");
    }

    // Write compressed mesh
    std::cout << "\n";
    std::string meshOutputFile = outputPrefix + ".k";
    console.info("Writing compressed mesh: " + meshOutputFile);
    KFileWriter writer;
    // ★`_ORTHO` 의 재질 방향(A · D)을 형상과 함께 돌린다(2026-12-04 · δ6a 설계 「권고대로 모두」 — map · bend 와 같은 셈: 옮기기 전 · 뒤 요소
    //   틀(절점 1 · 2 · 4)의 국소 회전 · 축마다 다른 eps 면 기운 모서리가 돈다 · d 가 0(A1 = BETA)이면 그대로)
    std::unordered_map<int, std::vector<std::string>> orthoExtra;
    {
        std::vector<int> failed;
        const size_t n = KooRemapper::ortho_rot::rotateOrthoElements(mesh, mesh,
            [&](int nid, Vector3D& p) { const Node* nd = mesh.getNode(nid); if (!nd) return false; p = nd->position; return true; },
            [&](int nid, Vector3D& p) { const Node* nd = mesh.getNode(nid); if (!nd) return false; p = nd->getEffectivePosition(); return true; },
            orthoExtra, &failed);
        if (n > 0) console.info("_ORTHO 재질 방향(A · D) — 요소 " + std::to_string(n) + " 개를 요소의 국소 회전으로 돌렸다");
        if (!failed.empty())
            console.warning("_ORTHO 요소 " + std::to_string(failed.size()) + " 개(첫 EID " + std::to_string(failed.front()) +
                            ")는 요소 틀(절점 1 · 2 · 4)을 세울 수 없어 A · D 를 그대로 두었다");
        writer.setVariantExtraOverride(&orthoExtra);
    }
    // map/shellmap 과 같은 경로로 쓴다 — 예전엔 writeFile() 로 *NODE/*ELEMENT_SOLID 만 써서
    // *KEYWORD/*PART/*SECTION/*MAT 이 빠진, 해석에 바로 못 쓰는 덱이 나왔다
    // (swelling 의 *MAT_ADD_THERMAL_EXPANSION 이 없는 파트를 가리켰다)
    if (!writer.writeFileWithSource(meshOutputFile, mesh, meshFile, true)) {
        console.error("Failed to write mesh: " + writer.getErrorMessage());
        return 1;
    }
    console.success("Compressed mesh written");
    if (const std::string w = KooRemapper::foamref::check("squeeze", meshFile, meshOutputFile); !w.empty()) console.warning(w);

    // Write dynain: stress mode or strain mode
    std::string dynainFile = outputPrefix + ".dynain";
    int dynainElementCount = 0;

    if (config.strainMode) {
        // strain_mode: write *INITIAL_STRAIN_SOLID directly — no material needed
        console.info("Writing strain dynain: " + dynainFile);
        // 메시 덱이 *INCLUDE 로 끌어가는 파일이다 — 개행을 메시와 맞춘다.
        KooRemapper::DeckWriter sf_w(dynainFile, KooRemapper::deck_newline::detect(meshFile));
        if (!sf_w.ok()) { console.error("Cannot write dynain: " + dynainFile); return 1; }
        std::ostream& sf = sf_w.stream();
        sf << "*KEYWORD\n";
        sf << "$\n$ KooRemapper - Initial Strain File (strain_mode)\n";
        sf << "$ Source: " << configFile << "\n$\n";
        sf << "*INITIAL_STRAIN_SOLID\n";
        sf << "$#    eid    nint   nhisv   large\n";
        sf << "$#   eps11     eps22     eps33     eps12     eps23     eps13\n";
        for (const auto& [eid, elem] : mesh.getElements()) {
            auto it = partConfigMap.find(elem.partId);
            if (it == partConfigMap.end()) continue;
            const auto& pc = *(it->second);
            if (pc.hasSwelling()) continue;
            if (elem.type == ElementType::QUAD4 || mesh.thickShellIds.count(eid)) continue;   // 솔리드만(섞인 파트 · 위 경고)
            // Card 1
            sf << std::setw(10) << eid
               << std::setw(8)  << 1
               << std::setw(8)  << 0
               << std::setw(8)  << 0 << "\n";
            // Card 2: 준 변형률 그대로(줄이면 음수 · 전단 0) — 10 칸 여섯(Vol_I). 부호는 아래 응력과 같다(2026-12-27 — 예전엔 반대 부호였다)
            sf << kw_real(pc.eps_x) << kw_real(pc.eps_y) << kw_real(pc.eps_z) << "       0.0       0.0       0.0\n";
            ++dynainElementCount;
        }
        sf << "*END\n";
        console.success("Strain dynain written: " + std::to_string(dynainElementCount) + " elements");
    } else {
        // stress mode: compute stress via Hooke's law -> *INITIAL_STRESS_SOLID
        MeshAnalysisResult results;
        results.hasMaterial = true;
        results.validElements = 0;
        results.invalidElements = 0;

        for (const auto& [eid, elem] : mesh.getElements()) {
            auto it = partConfigMap.find(elem.partId);
            if (it == partConfigMap.end()) continue;

            const auto& pc = *(it->second);
            if (pc.hasSwelling()) continue;
            if (elem.type == ElementType::QUAD4 || mesh.thickShellIds.count(eid)) continue;   // 솔리드만(섞인 파트 · 위 경고)

            double matE = 0, matNu = 0;
            if (hasYamlMaterial) {
                matE = config.E;
                matNu = config.nu;
            } else if (const auto m = partMats.find(elem.partId); m != partMats.end()) {
                matE = m->second.E;
                matNu = m->second.nu;
            }

            if (matE <= 0) { results.invalidElements++; continue; }

            // 줄인 파트는 압축(음수)이다(2026-12-27 · 사용자 결정 — 예전엔 반대 부호라 풀면 더 줄어들었다 · OpenRadioss 로 확인)
            StrainTensor strain(pc.eps_x, pc.eps_y, pc.eps_z, 0.0, 0.0, 0.0);
            StressTensor stress = StressTensor::fromStrain(strain, matE, matNu);

            ElementResult er;
            er.elementId = elem.id;
            er.stress = stress;
            er.strain = strain;
            er.isValid = true;
            er.vonMisesStress = stress.vonMises();
            er.vonMisesStrain = strain.vonMisesStrain();
            results.elementResults.push_back(er);
            results.validElements++;
        }

        console.info("Writing dynain: " + dynainFile);
        DynainWriter dynainWriter;
        dynainWriter.setFieldWidth(reader.deckFieldWidth());   // LONG 메시면 dynain 도 LONG=Y
        if (!dynainWriter.writeFile(dynainFile, results, StrainType::ENGINEERING,
                                    meshFile, "squeeze: " + configFile)) {
            console.error("Failed to write dynain: " + dynainWriter.getErrorMessage());
            return 1;
        }
        dynainElementCount = results.validElements;
        console.success("Dynain written: " + std::to_string(dynainElementCount) + " elements");
        std::set<int> solids;   // 메시가 이미 가진 초기 응력과 겹친 요소를 말한다(덱은 그대로 · 2026-12-23)
        for (const auto& er : results.elementResults) solids.insert(er.elementId);
        if (const std::string w = KooRemapper::initial_stress::doubledInDeck(meshFile, solids, KooRemapper::initial_stress::oneRunHow()); !w.empty()) console.warning(w);
    }

    // Build swelling thermal expansion cards
    std::string swellingCards;
    {
        const bool hasSwelling = std::any_of(config.parts.begin(), config.parts.end(), [](const PartSqueezeConfig& p) { return p.hasSwelling(); });
        sq_SwellRamp ramp;
        if (hasSwelling) ramp = sq_swellRamp(config, meshFile, mesh, console);
        else if (config.swellingTime > 0) console.warning("swelling_time 은 쓰지 않았다 — swelling 을 적은 파트가 없다");
        std::set<int> rampNodes;   // 파트가 나눠 쓰는 절점도 한 번만
        for (const auto& partConfig : config.parts) {
            if (!partConfig.hasSwelling()) continue;

            // *MAT_ADD_THERMAL_EXPANSION: CTE = swelling, will use DT=1.0. 첫 칸은 PID 다(Vol_II 2-139) — 예전엔 MID 를 적어 PID ≠ MID 인 덱에서
            // 다른 파트에(그 번호의 파트가 없으면 아무 데도) 걸렸다(2026-12-23)
            char buf[256];
            swellingCards += "$\n";
            swellingCards += "$ Swelling for Part " + std::to_string(partConfig.pid) + "\n";
            swellingCards += "$\n";
            swellingCards += "*MAT_ADD_THERMAL_EXPANSION\n";
            swellingCards += "$#     pid      lcid      mult     lcidy     multy\n";
            snprintf(buf, sizeof(buf), "%10d%10d%10.4g%10d%10.4g\n",
                     partConfig.pid, 0, partConfig.swelling, 0, 0.0);
            swellingCards += buf;

            // Collect nodes for this part for *INITIAL_TEMPERATURE
            // 2차 솔리드는 중간절점까지 — 온도를 코너에만 주면 중간절점이 0 도라 요소 안 팽창이 고르지 않다(2026-12-04)
            std::set<int> partNodeIds;
            for (const auto& [eid, elem] : mesh.getElements()) {
                if (elem.partId == partConfig.pid) mesh.forEachElementNode(elem, [&](int nid) { partNodeIds.insert(nid); });
            }
            if (ramp.lcid > 0) {
                rampNodes.insert(partNodeIds.begin(), partNodeIds.end());   // 처음 온도 1 은 0 에서 시작하는 곡선과 어긋나 쓰지 않는다
            } else {
                swellingCards += "*INITIAL_TEMPERATURE_NODE\n";
                swellingCards += "$#     nid      temp       loc\n";
                for (int nid : partNodeIds) {
                    snprintf(buf, sizeof(buf), "%10d%10.4g%10d\n", nid, 1.0, 0);
                    swellingCards += buf;
                }
            }

            console.success("Swelling cards generated for Part " +
                          std::to_string(partConfig.pid) + ": " +
                          std::to_string(partNodeIds.size()) + " nodes, alpha=" +
                          std::to_string(partConfig.swelling));
        }
        if (ramp.lcid > 0) {
            char buf[256];
            snprintf(buf, sizeof(buf), "$\n$ Swelling temperature 0 -> 1 over time\n$\n*DEFINE_CURVE\n$#    lcid      sidr       sfa       sfo      offa      offo    dattyp\n%10d%10d%10s%10s%10s%10s%10d\n",
                     ramp.lcid, 0, "1.0", "1.0", "0.0", "0.0", 0);
            swellingCards += buf;
            for (const auto& [t, v] : {std::pair<double, double>{0.0, 0.0}, {ramp.time, 1.0}, {ramp.hold, 1.0}}) {
                snprintf(buf, sizeof(buf), "%20.10E%20.10E\n", t, v);
                swellingCards += buf;
            }
            swellingCards += "*LOAD_THERMAL_VARIABLE_NODE\n$#     nid        ts        tb      lcid\n";
            for (int nid : rampNodes) {
                snprintf(buf, sizeof(buf), "%10d%10s%10s%10d\n", nid, "1.0", "0.0", ramp.lcid);
                swellingCards += buf;
            }
            snprintf(buf, sizeof(buf), "Swelling temperature: 0 -> 1 over %g (*LOAD_THERMAL_VARIABLE_NODE, %zu nodes, LCID %d)%s", ramp.time, rampNodes.size(), ramp.lcid,
                     config.relax.enabled ? " — 이완 단계에는 걸리지 않고 본 해석에서 오른다" : "");
            console.success(buf);
        } else if (hasSwelling) {
            // 예전 산출 그대로 — 이 카드만으로는 부풀지 않는다
            console.warning("swelling: 온도 하중(*LOAD_THERMAL_VARIABLE)을 쓰지 않았다 — " + ramp.why + ". 이 산출의 *INITIAL_TEMPERATURE_NODE 만으로는 부풀지 않는다(열 해석만 읽고, 팽창은 온도가 바뀐 만큼 생긴다)");
        }
    }

    // Append *INCLUDE (dynain) + swelling cards to compressed mesh
    {
        // Get just the dynain filename for *INCLUDE
        std::string dynainBasename = dynainFile;
        size_t slashPos = dynainBasename.find_last_of("/\\");
        if (slashPos != std::string::npos) {
            dynainBasename = dynainBasename.substr(slashPos + 1);
        }

        bool hasDynain = (dynainElementCount > 0);

        // Re-read the compressed mesh and insert before the first *END
        // 자기 산출 덱을 다시 읽어 덮어쓴다 — 개행은 덮어쓰기 전에 봐 둔다.
        const KooRemapper::DeckNewline meshNl = KooRemapper::deck_newline::detect(meshOutputFile);
        std::ifstream srcFile(meshOutputFile);
        if (!srcFile.is_open()) {
            console.error("Failed to re-read compressed mesh");
            return 1;
        }
        std::vector<std::string> meshLines;
        for (std::string line; std::getline(srcFile, line);) meshLines.push_back(line);
        srcFile.close();

        // 덧붙이는 카드(dynain *INCLUDE · 열팽창 · DR) — 주 덱의 **첫** *END 앞에 한 벌만(없으면 끝에 붙이고 *END 를 쓴다).
        // 예전엔 *END 마다 넣어, 첫 *END 뒤를 그대로 두는 메시 쓰기(KFileWriter · 854b383) 뒤로는 *END 가 둘인 덱에 두 벌이 나갔다
        std::string appendix;
        if (hasDynain) {
            appendix += "*INCLUDE\n";
            appendix += dynainBasename + "\n";
        }
        if (!swellingCards.empty()) {
            appendix += swellingCards;
        }
        if (config.relax.enabled) {
            const auto& rc = config.relax;
            if (rc.endtime > 0) {
                char tbuf[64];
                snprintf(tbuf, sizeof(tbuf), "*CONTROL_TERMINATION\n$#  endtim\n%10.4g\n", rc.endtime);
                appendix += tbuf;
            }
            appendix += relax_generateCards(rc.level, rc.mode, rc.drterm,
                rc.nrcyckOvr, rc.drtolOvr, rc.drfctrOvr,
                rc.tssfdrOvr, rc.irelalOvr, rc.edttlOvr, rc.d3drlf);
        }
        const bool endFound = KooRemapper::deckscan::firstEndLine(meshLines) < meshLines.size();
        KooRemapper::deckscan::insertBeforeFirstEnd(meshLines, {appendix});
        if (!endFound) meshLines.push_back("*END");
        std::string meshContent;
        for (const auto& l : meshLines) meshContent += l + "\n";

        KooRemapper::DeckWriter dstFile_w(meshOutputFile, meshNl);
        if (!dstFile_w.ok()) {
            console.error("Failed to write mesh with additions");
            return 1;
        }
        dstFile_w.stream() << meshContent;
        dstFile_w.close();

        if (hasDynain) {
            console.success("Added *INCLUDE to: " + meshOutputFile);
        }
        if (!swellingCards.empty()) {
            console.success("Added thermal expansion cards to: " + meshOutputFile);
        }
        if (config.relax.enabled) {
            const auto& rc = config.relax;
            static const char* lvNames[5] = {"fast","standard","stable","conservative","max"};
            int li = std::max(0, std::min(4, rc.level - 1));
            char rbuf[128];
            snprintf(rbuf, sizeof(rbuf), "[relax] Inserted *CONTROL_DYNAMIC_RELAXATION  level=%d(%s)  mode=%s%s",
                rc.level, lvNames[li], rc.mode.c_str(), rc.d3drlf ? "  +D3DRLF" : "");
            console.success(rbuf);
            if (rc.endtime > 0) {
                char tbuf[64];
                snprintf(tbuf, sizeof(tbuf), "[relax] Inserted *CONTROL_TERMINATION  endtim=%g", rc.endtime);
                console.println(tbuf);
            }
        }
    }

    timer.stop();
    std::cout << "\n";
    console.info("Total time: " + timer.elapsedString());

    return 0;
}

/**
 * Assemble: combine operations (replace, squeeze) on a full model
 */
// 처리 이름(YAML type 낱말) — 뒤 처리가 앞 처리의 요소를 못 읽을 때 그 거절 글에 쓴다(사용자 결정 F2-2 · 2026-12-05)
static std::string asm_opLabel(const AssemblyOperation& op) {
    switch (op.type) {
        case AssemblyOperation::REPLACE: return "replace";
        case AssemblyOperation::SQUEEZE: return "squeeze";
        case AssemblyOperation::RESTACK: return "restack";
        case AssemblyOperation::BEND: return "bend";
        case AssemblyOperation::INDENT: return "indent";
        case AssemblyOperation::FORMSTRAIN: return "formstrain";
        case AssemblyOperation::TET10_CONVERT: return op.tet10.convertType.empty() ? std::string("convert") : op.tet10.convertType;
        case AssemblyOperation::REFINE: return "refine";
        case AssemblyOperation::ELFORM: return "elform";
        case AssemblyOperation::DISCONNECT: return "disconnect " + op.disconnect.mode;
        case AssemblyOperation::IGA: return "iga";
        case AssemblyOperation::WARPAGE: return "warpage";
        case AssemblyOperation::OFFSET: return "offset";
        case AssemblyOperation::WRAP: return "wrap";
        case AssemblyOperation::GENERATE: return "generate";
        case AssemblyOperation::FILLET: return "fillet";
        case AssemblyOperation::CNRB2SOLID: return "cnrb2solid";
        case AssemblyOperation::BATTERY: return "battery";
        case AssemblyOperation::SPLIT: return "split";
        case AssemblyOperation::MERGE: return "merge";
        case AssemblyOperation::EXTRACT_SURFACE: return "extract_surface";
        case AssemblyOperation::LOAD: return "load";
        case AssemblyOperation::CONTACT: return "contact";
        case AssemblyOperation::BOUNDARY: return "boundary";
        case AssemblyOperation::RBE: return "rbe";
        case AssemblyOperation::STRIP: return "strip";
        default: return "앞 처리";
    }
}

int runAssemble(const std::string& configFile, const ConsoleOutput& console, bool strictNoWrite) {
    Timer timer;

    // Determine config directory for relative paths
    std::string configDir;
    size_t slashPos = configFile.find_last_of("/\\");
    if (slashPos != std::string::npos) {
        configDir = configFile.substr(0, slashPos);
    }

    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(configFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("assemble", tabLine));
            return 1;
        }
    }

    // 1. Read assembly config
    console.info("Reading assembly config: " + configFile);
    AssemblyConfigReader configReader;
    AssemblyConfig config;
    try {
        config = configReader.readFile(configFile);
    } catch (const std::exception& e) {
        // 멈추기 전에 모은 모르는 키 경고부터(D12 · 2026-12-04 — 오타가 오류의 까닭인 때가 많다)
        for (const auto& w : configReader.lastWarnings()) console.warning(w);
        console.error("Failed to read config: " + std::string(e.what()));
        return 1;
    }
    const size_t itemCount = config.operations.empty() ? 0 : config.operations.back().item;   // 설정에 적은 항목 수(파트마다 편 처리는 한 항목)
    console.success("Config: " + std::to_string(itemCount) + " operation(s)");
    for (const auto& w : config.warnings) console.warning(w);   // D12 — 모르는 키(rc 그대로)

    // Resolve base model path relative to config
    std::string baseModelPath = config.baseModel;
    if (!configDir.empty() && !baseModelPath.empty() &&
        !(baseModelPath.size() >= 2 && baseModelPath[1] == ':') &&
        baseModelPath[0] != '/' && baseModelPath[0] != '\\') {
        baseModelPath = configDir + "/" + baseModelPath;
    }

    // Resolve output path
    std::string outputPrefix = config.output;
    if (!configDir.empty() && !outputPrefix.empty() &&
        !(outputPrefix.size() >= 2 && outputPrefix[1] == ':') &&
        outputPrefix[0] != '/' && outputPrefix[0] != '\\') {
        outputPrefix = configDir + "/" + outputPrefix;
    }
    // writeOutput appends ".k" - strip trailing ".k" from output if present
    if (outputPrefix.size() >= 2 && outputPrefix.substr(outputPrefix.size() - 2) == ".k")
        outputPrefix = outputPrefix.substr(0, outputPrefix.size() - 2);

    // 2. Load base model (skip if first op is 'generate')
    ModelAssembler assembler;
    // ★쓰기 관문(2026-11-07) — in-place(output == base_model)는 매뉴얼 「공통 특성」에 적힌 쓰임이라 덱 산출만은 주 덱 그 자체여도
    //   된다. 인클루드 · 설정 · 처리들의 입력(detail_flat · dat · bundle · dynain …)과 곁 파일(dynain · IGA)은 writeOutput 이 막는다
    assembler.setInPlaceAllowed(true);
    assembler.noteInput(configFile, "설정 YAML");
    assembler.setDynamicRelaxation(config.dynamicRelaxation);
    assembler.setDynainEmbed(config.dynainEmbed);
    assembler.setFlattenIncludes(config.flattenIncludes);   // 로드 전에 — base_model 의 닫힘을 펼쳐 읽는다
    assembler.setStrictNoWrite(strictNoWrite || config.strictNoWrite);
    // `--strict-no-write` 로 멈출 때 — 덱 머리에 실리던 목록을 콘솔로 내고 마지막 줄은 [ERROR] 한 줄(플랫폼은 끝 줄로 요약한다).
    //   ★처리 루프가 앞서 쓴 곁 파일(battery 덱 · warpage 진단 셋)은 지우고 목록을 낸다 — 실행 전에 있던 파일은 지우지 않는다(2026-12-03 ·
    //   D18 사용자 결정 「이번 실행이 쓴 것은 지운다」). 예전엔 덱 · dynain 만 쓰지 않고 곁 파일은 남았다
    const bool noWrite = strictNoWrite || config.strictNoWrite;
    auto dropSideFiles = [&]() {
        std::vector<std::string> removed, kept;
        assembler.removeMidRunWrites(removed, kept);
        if (!removed.empty()) {
            console.warning("[assemble] --strict-no-write — 이 실행이 앞서 쓴 곁 파일 " + std::to_string(removed.size()) + " 개를 지웠다");
            for (const auto& f : removed) console.println("  지움: " + f);
        }
        if (!kept.empty()) {
            console.warning("[assemble] --strict-no-write — 실행 전부터 있던 곁 파일 " + std::to_string(kept.size()) +
                            " 개는 지우지 않았다(이 실행이 덮어썼다)");
            for (const auto& f : kept) console.println("  남김: " + f);
        }
    };
    auto refuseNoWrite = [&]() -> bool {
        std::vector<std::string> listing;
        const std::string why = assembler.strictNoWriteRefusal(listing);
        if (why.empty()) return false;
        for (const auto& l : listing) console.println(l);
        dropSideFiles();
        console.error("[assemble] " + why);
        return true;
    };
    // ★`--strict-no-write` 로 돈 실행이 처리 실패 · 덱 쓰기 실패로 멈출 때도 이 실행이 앞서 쓴 곁 파일을 지운다(2026-12-04 · δ4 탐침
    //   snw_attack G — restack(못 옮긴 자리) → battery → 뒤의 merge(pid_refs: warn)가 없는 PID 로 실패하면 battery 덱이 남았다). D18 결정
    //   「이번 실행이 쓴 곁 파일은 지운다」 — 플래그 없는 실행은 예전 그대로(실패해도 곁 파일은 남는다). 마지막 줄은 그대로 [ERROR]
    auto failRun = [&](const std::string& msg) -> int {
        if (noWrite) dropSideFiles();
        console.error(msg);
        return 1;
    };
    bool firstIsGenerate = !config.operations.empty() &&
                           config.operations[0].type == AssemblyOperation::GENERATE;
    // 맨 앞에 이어진 strip 의 수 — 리더가 요소를 잃은 덱의 거절은 그 strip 들이 끝난 뒤에 판정한다(2026-12-23 · 셸을 지우면 겹침이 없어지는 덱)
    size_t leadingStrips = 0;
    while (leadingStrips < config.operations.size() && config.operations[leadingStrips].type == AssemblyOperation::STRIP) ++leadingStrips;
    if (!firstIsGenerate) {
        console.info("Loading base model: " + baseModelPath);
        if (!assembler.loadBaseModel(baseModelPath, false, leadingStrips > 0)) {
            console.error(assembler.getErrorMessage());
            return 1;
        }
        console.success("Loaded " + std::to_string(assembler.getNodeCount()) + " nodes, " +
                       std::to_string(assembler.getElementCount()) + " elements, " +
                       std::to_string(assembler.getPartCount()) + " parts");
    }

    // ★루프 안에서 덱보다 먼저 쓰는 곁 파일(warpage 진단 · battery 덱)을 무엇이든 쓰기 전에 이 실행의 모든 입력과 견준다(2026-11-07)
    if (!assembler.planRunWrites(config.operations, configDir, outputPrefix)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    // Determine material
    double matE = config.E;
    double matNu = config.nu;

    // 3. Apply operations
    std::cout << "\n";
    for (size_t i = 0; i < config.operations.size(); ++i) {
        const auto& op = config.operations[i];

        console.info("Operation " + std::to_string(op.item) + "/" + std::to_string(itemCount) + ":" +
                     (op.partNote.empty() ? "" : " " + op.partNote));

        assembler.beginStep(op.item, asm_opLabel(op));
        bool ok = false;
        if (assembler.splitChainRefused(asm_opLabel(op), op)) {
            // 앞 disconnect 가 나눈 연결을 이 처리가 읽지 못한다(사용자 결정 12-22 · B1) — 판정은 이 한 곳 · 아래 !ok 가 멈춘다
        } else if (op.type == AssemblyOperation::REPLACE) {
            ok = assembler.applyReplace(op.replace, matE, matNu, configDir);
        } else if (op.type == AssemblyOperation::SQUEEZE) {
            ok = assembler.applySqueeze(op.squeeze, matE, matNu);
        } else if (op.type == AssemblyOperation::RESTACK) {
            ok = assembler.applyRestack(op.restack, matE, matNu);
        } else if (op.type == AssemblyOperation::BEND) {
            ok = assembler.applyBend(op.bend, matE, matNu, configDir);
        } else if (op.type == AssemblyOperation::INDENT) {
            ok = assembler.applyIndent(op.indent, matE, matNu);
        } else if (op.type == AssemblyOperation::FORMSTRAIN) {
            ok = assembler.applyFormStrain(op.formstrain);
        } else if (op.type == AssemblyOperation::TET10_CONVERT) {
            // target_pids 는 한 처리로(2026-12-06 · G2 — 나눠 쓰는 섹션의 「그 섹션을 쓰는 파트가 모두 바뀐다」 를 보려면 대상 전체가 한 번이어야 한다)
            ok = assembler.applyTet10Convert(op.tet10);
        } else if (op.type == AssemblyOperation::REFINE) {
            ok = assembler.applyRefine(op.refine);
        } else if (op.type == AssemblyOperation::ELFORM) {
            std::set<int> later;
            for (size_t j = i + 1; j < config.operations.size(); ++j)
                if (config.operations[j].type == AssemblyOperation::REPLACE) later.insert(config.operations[j].replace.targetPid);
            assembler.setReplacedLater(later);
            ok = assembler.applyElform(op.elform);   // target_pids 는 한 처리로(convert 와 같은 까닭 · G2)
        } else if (op.type == AssemblyOperation::DISCONNECT) {
            ok = assembler.applyDisconnect(op.disconnect);
        } else if (op.type == AssemblyOperation::IGA) {
            ok = assembler.applyIGA(op.iga, outputPrefix);
        } else if (op.type == AssemblyOperation::WARPAGE) {
            // ★target_pids 는 그 파트들을 한 판으로 — 한 처리 · 한 중면(2026-12-04 · 사용자 결정 「여러 파트를 한 판으로」).
            //   예전엔 PID 마다 따로 돌려 적층 판의 층마다 제 중면이 됐다. 파트마다 따로 하려면 warpage 처리를 따로 적는다
            ok = assembler.applyWarpage(op.warpage, matE, matNu, configDir);
        } else if (op.type == AssemblyOperation::OFFSET) {
            ok = assembler.applyOffset(op.offset, matE, matNu);
        } else if (op.type == AssemblyOperation::MATSWAP) {
            ok = assembler.applyMatswap(op.matswap, configDir);
        } else if (op.type == AssemblyOperation::MATDB) {
            ok = assembler.applyMatdb(op.matdb, configDir);
        } else if (op.type == AssemblyOperation::LOAD) {
            ok = assembler.applyLoad(op.load);
        } else if (op.type == AssemblyOperation::CONTACT) {
            ok = assembler.applyContact(op.contact);
        } else if (op.type == AssemblyOperation::BOUNDARY) {
            ok = assembler.applyBoundary(op.boundary);
        } else if (op.type == AssemblyOperation::RBE) {
            ok = assembler.applyRbe(op.rbe);
        } else if (op.type == AssemblyOperation::WRAP) {
            ok = assembler.applyWrap(op.wrap, matE, matNu);
        } else if (op.type == AssemblyOperation::UPDATE) {
            // Resolve dynain path relative to config directory
            UpdateOperation updateOp = op.update;
            // YAML 이 현재 폴더에 있으면 configDir 이 비어 '/파일' 로 루트를 찾았고, 폴더가 붙은 상대 경로
            // ('../x/dr.dynain')는 실행 폴더 기준이라 단독 update 와 결과가 갈렸다 — base_model 과 같은 규칙으로.
            if (!configDir.empty() && !updateOp.dynainFile.empty() &&
                !(updateOp.dynainFile.size() >= 2 && updateOp.dynainFile[1] == ':') &&
                updateOp.dynainFile[0] != '/' && updateOp.dynainFile[0] != '\\') {
                updateOp.dynainFile = configDir + "/" + updateOp.dynainFile;
            }
            ok = assembler.applyUpdate(updateOp);
        } else if (op.type == AssemblyOperation::DATABASE) {
            ok = assembler.applyDatabase(op.database);
        } else if (op.type == AssemblyOperation::CONTROL) {
            ok = assembler.applyControl(op.control);
        } else if (op.type == AssemblyOperation::GENERATE) {
            ok = assembler.applyGenerate(op.generate);
        } else if (op.type == AssemblyOperation::FILLET) {
            ok = assembler.applyFillet(op.fillet);
        } else if (op.type == AssemblyOperation::CNRB2SOLID) {
            ok = assembler.applyCnrb2Solid(op.cnrb2solid);
        } else if (op.type == AssemblyOperation::HFDAMP) {
            ok = assembler.applyHFDamp(op.hfdamp);
        } else if (op.type == AssemblyOperation::BATTERY) {
            ok = assembler.applyBattery(op.battery, configDir, outputPrefix);
        } else if (op.type == AssemblyOperation::SPLIT) {
            ok = assembler.applySplit(op.split);
        } else if (op.type == AssemblyOperation::MERGE) {
            ok = assembler.applyMerge(op.merge);
        } else if (op.type == AssemblyOperation::STRIP) {
            ok = assembler.applyStrip(op.strip) && !(i + 1 == leadingStrips && assembler.readerLossRefused("strip 뒤에 남은 덱의"));
        } else if (op.type == AssemblyOperation::EXTRACT_SURFACE) {
            ok = assembler.applyExtractSurface(op.extractSurface);
        } else if (op.type == AssemblyOperation::IDENTITY) {
            ok = true;   // 아무것도 바꾸지 않는다 — 읽은 덱이 쓰기 경로를 그대로 지나간다
        }

        // 이 처리가 지운 요소에 앞 처리의 초기 응력이 남으면 멈춘다(두 걸음과 같은 rc 1 · pid_refs: warn 이면 두 걸음처럼 경고만 — 2026-12-23)
        const bool refsWarn = (op.type == AssemblyOperation::RESTACK && op.restack.pidRefs == "warn") ||
                              (op.type == AssemblyOperation::MERGE && op.merge.pidRefs == "warn");
        if (ok && assembler.resultsOnRemovedElements(asm_opLabel(op), refsWarn)) ok = false;
        if (!ok) return failRun((op.partNote.empty() ? "" : op.partNote + " — ") + assembler.getErrorMessage());
        // ★이 처리가 더한 요소 · 차수를 바꾼 요소에 이름을 단다 — 뒤 처리가 그것을 못 읽으면 그 이름으로 거절한다(사용자 결정 F2-2 · 2026-12-05)
        assembler.noteOpFinished(asm_opLabel(op));

        // Print info messages from assembler
        for (const auto& msg : assembler.infoMessages) {
            console.println(msg);
        }
        assembler.infoMessages.clear();
        // `--strict-no-write` — 못 옮긴 자리가 생기면 그 자리에서 멈춘다(덱은 어차피 쓰지 않는다 — 뒤 처리가 곁 파일을 쓰기 전에).
        //   뒤에 pid_refs: warn 인 restack · merge · fillet 이 있으면 끝 판정이 warn 으로 바뀔 수 있어 끝까지 간다(플래그 없는 판정과 같게 ·
        //   fillet 은 G5 · 2026-12-06 — 빠져 있어 그 꼴은 플래그를 주면 rc 1 · 빼면 rc 0 으로 갈렸다)
        bool laterWarn = false;
        for (size_t j = i + 1; j < config.operations.size(); ++j) {
            const auto& o = config.operations[j];
            if ((o.type == AssemblyOperation::RESTACK && o.restack.pidRefs == "warn") ||
                (o.type == AssemblyOperation::MERGE && o.merge.pidRefs == "warn") ||
                (o.type == AssemblyOperation::FILLET && o.fillet.pidRefs == "warn")) laterWarn = true;
        }
        if (!laterWarn && refuseNoWrite()) return 1;
    }

    // 4. Write output
    std::cout << "\n";
    if (refuseNoWrite()) return 1;
    console.info("Writing output: " + outputPrefix + ".k");
    if (!assembler.writeOutput(outputPrefix)) return failRun(assembler.getErrorMessage());
    console.success("Output written");
    // writeOutput 안에서 나온 말(파트별 요소 수 대조·왕복 검증)도 보여 준다 — 위 반복문은
    // 쓰기 전에 돌아 이 줄들을 놓쳤다. 무증상 결함은 이 표로만 드러난다.
    for (const auto& msg : assembler.infoMessages) console.println(msg);
    assembler.infoMessages.clear();

    // Summary
    if (assembler.getAddedNodeCount() > 0 || assembler.getAddedElementCount() > 0) {
        console.println("  Added: " + std::to_string(assembler.getAddedNodeCount()) +
                        " nodes, " + std::to_string(assembler.getAddedElementCount()) + " elements");
    }
    int dynainCount = static_cast<int>(assembler.getAccumulatedResults().size());
    if (dynainCount > 0) {
        std::string dynainMode = config.dynainEmbed ? " (embedded in .k)" : " (separate .dynain)";
        console.success("Dynain: " + std::to_string(dynainCount) + " elements" + dynainMode);
    }

    timer.stop();
    std::cout << "\n";
    console.info("Total time: " + timer.elapsedString());

    return 0;
}
