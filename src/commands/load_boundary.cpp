#include "load_boundary.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "assembly/ModelAssembler.h"
#include "assembly/AssemblyConfig.h"
#include "cli/ConsoleOutput.h"
#include <algorithm>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/load]]
//   @lat: [[commands/boundary]]
//   @lat: [[commands/rbe]]

using namespace KooRemapper;

int runLoad(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("load", tabLine));
            return 1;
        }
    }

    KooRemapper::YamlIn f(yamlFile, {}, {"direction"});   // 논리 줄 — 여러 줄 값과 여러 줄 목록을 한 줄로 읽는다
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    std::string configDir;
    size_t lastSlash = yamlFile.find_last_of("/\\");
    if (lastSlash != std::string::npos) configDir = yamlFile.substr(0, lastSlash);

    auto trim = [](const std::string& s) -> std::string {
        size_t a=0, b=s.size();
        while (a<b && std::isspace((unsigned char)s[a])) ++a;
        while (b>a && std::isspace((unsigned char)s[b-1])) --b;
        return s.substr(a,b-a);
    };
    auto countIndent = [](const std::string& s) -> int {
        int n=0; while (n<(int)s.size() && s[n]==' ') ++n; return n;
    };
    // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
    //   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
    auto stripQuotes = [](const std::string& s) -> std::string {
        return KooRemapper::yamlDecodeQuotedScalar(s);
    };

    std::string modelFile, outputFile;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    // D12(2026-12-03) — 맨 위 키와 목록 항목 키(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard topG("load", {"model", "flatten_includes", "output", "loads"});
    KooRemapper::YamlKeyGuard itemG("load", {"part", "mode", "value", "select", "angle", "set_id", "contact_id", "curve", "direction"});
    LoadOperation loadOp;
    bool inLoadsList = false;
    int loadsListIndent = 0;
    bool inLoadItem = false;
    int loadItemIndent = 0;
    bool inCurveList = false;
    int curveListIndent = 0;

    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back()=='\r') ln.pop_back();
        int indent = countIndent(ln);
        std::string tr = trim(ln);
        if (tr.empty() || tr[0]=='#') continue;

        // Exit loads list
        if (inLoadsList && indent <= loadsListIndent && tr.substr(0,2) != "- ") {
            inLoadsList = false;
            inLoadItem = false;
            inCurveList = false;
        }

        // Exit curve list
        // 예전엔 'curve:' 보다 얕은 다음 하중 항목 '- part: 2' 도 곡선 점으로 삼켜 하중 케이스가 합쳐졌다
        if (inCurveList && (indent < curveListIndent ||
                            (indent == curveListIndent && tr != "-" && tr.substr(0,2) != "- "))) {
            inCurveList = false;
        }

        // Curve points: - [0.0, 1.0]
        if (inCurveList && (tr == "-" || tr.substr(0,2) == "- ")) {   // 값 없는 대시 줄(「-」 하나)도 항목(2026-12-13 결정 — rc 1)
            std::string rest = trim(KooRemapper::yamlStripComment(tr.substr(std::min<size_t>(2, tr.size()))));
            // 괄호 목록 꼴로 수 둘 [t, v](사용자 결정 Q5 — 그 밖 · 원소 수가 틀리면 rc 1 · 원소는 수 칸 한 규칙) — 예전엔 그 점을 말없이
            //   버렸고 「[0, 1, 2]」 의 값은 앞머리 「1」 이었다
            const std::vector<double> tv = KooRemapper::yamlRealList("curve", rest, 2);
            LoadCurvePoint pt;
            pt.time = tv[0];
            pt.value = tv[1];
            loadOp.loads.back().curve.push_back(pt);
            continue;
        }

        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = trim(tr.substr(0, cp));
        std::string val = stripQuotes(trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        if (!inLoadsList) {
            if      (key == "model")  modelFile = val;
            else if (key == "flatten_includes") { bool ok = true; flattenIncludes = KooRemapper::yamlBoolValue(val, ok); if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)"); }
            else if (key == "output") outputFile = val;
            else if (key == "loads") {
                inLoadsList = true;
                loadsListIndent = indent;
            }
            else if (auto m = topG.check(key); !m.empty()) console.warning(m);   // D12
            continue;
        }

        // Load list item start
        // ★대시 줄 키도 하위 줄과 같은 집합으로 읽는다(2026-12-13) — 예전엔 part · mode · value · select · angle · set_id · contact_id 만
        //   읽어 첫 줄에 둔 direction · curve 를 말없이 버렸다. 대시 뒤 키를 아래 하위 키 처리로 넘긴다(곡선 목록의 기준 열은 그 키의 열)
        bool dashKey = false;
        int keyCol = indent;
        if (inLoadsList && tr.substr(0,2) == "- " && indent > loadsListIndent) {
            loadOp.loads.push_back({});
            inLoadItem = true;
            inCurveList = false;
            loadItemIndent = indent;
            std::string rest = trim(tr.substr(2));
            size_t rcp = rest.find(':');
            if (rcp == std::string::npos) continue;
            key = trim(rest.substr(0, rcp));
            val = stripQuotes(trim(KooRemapper::yamlStripComment(rest.substr(rcp+1))));
            keyCol = indent + static_cast<int>(tr.size() - rest.size());
            dashKey = true;
        }

        // Sub-keys of current load item
        if (inLoadItem && (indent > loadItemIndent || dashKey)) {
            auto& lcase = loadOp.loads.back();
            if (auto m = itemG.check(key, "loads[] 항목"); !m.empty()) console.warning(m);   // D12

            if (key == "curve") {
                inCurveList = true;
                curveListIndent = keyCol;
                continue;
            }

            if (key == "direction") {   // 괄호 목록 꼴로 수 셋(사용자 결정 Q5 — 그 밖 · 빈 목록 · 원소 수가 틀리면 rc 1 · 예전엔 말없이 버렸다)
                const std::vector<double> d = KooRemapper::yamlRealList("direction", val, 3);
                for (int di = 0; di < 3; ++di) lcase.direction[di] = d[di];
                continue;
            }

            if      (key == "part") {
                KooRemapper::yamlPartRef(val, lcase.pid, lcase.partName);   // 값 전체가 정수면 PID · 아니면 이름(Q3 · U4 — 예전엔 「1abc」 가 PID 1)
            }
            else if (key == "mode")       lcase.mode = val;
            else if (key == "value")      { lcase.value = KooRemapper::yamlReal("value", val); }
            else if (key == "select")     lcase.select = val;
            else if (key == "angle")      { lcase.angle = KooRemapper::yamlReal("angle", val); }
            else if (key == "set_id")     { lcase.setId = KooRemapper::yamlInt("set_id", val); }
            else if (key == "contact_id") { lcase.contactId = KooRemapper::yamlInt("contact_id", val); }
        }
    }
    f.close();

    if (modelFile.empty()) { console.error("[load] 'model' not specified"); return 1; }
    if (outputFile.empty()) { console.error("[load] 'output' not specified"); return 1; }
    if (loadOp.loads.empty()) { console.error("[load] 'loads' list is empty"); return 1; }

    // 실제로 구현된 값만 받는다 — 예전엔 mode: gravity 가 조용히 압력 하중(*LOAD_SEGMENT_SET)이 되고
    // select: all 이 select: direction 과 똑같이 돌았다 (둘 다 구현된 적이 없는 값)
    for (size_t i = 0; i < loadOp.loads.size(); ++i) {
        const auto& lc = loadOp.loads[i];
        std::string where = "[load] loads[" + std::to_string(i) + "]";
        if (lc.mode != "pressure" && lc.mode != "force" && lc.mode != "normal_pressure") {
            console.error(where + ": unsupported mode '" + lc.mode +
                          "' (allowed: pressure, force, normal_pressure)");
            return 1;
        }
        if (lc.select != "direction" && lc.select != "set" && lc.select != "tied") {
            console.error(where + ": unsupported select '" + lc.select +
                          "' (allowed: direction, set, tied)");
            return 1;
        }
    }

    modelFile = KooRemapper::yamlResolvePath(configDir, modelFile);   // YAML 폴더 기준(절대 경로는 그대로)

    std::string outputPrefix = outputFile;
    if (outputPrefix.size() > 2 && outputPrefix.substr(outputPrefix.size()-2) == ".k")
        outputPrefix = outputPrefix.substr(0, outputPrefix.size()-2);
    outputPrefix = KooRemapper::yamlResolvePath(configDir, outputPrefix);

    console.println("[load] Model: " + modelFile);
    console.println("[load] Output: " + outputPrefix + ".k");
    console.println("[load] Load cases: " + std::to_string(loadOp.loads.size()));

    ModelAssembler assembler;
    assembler.setOpLabel("load");   // 쓰기 앞 겹친 번호 관문(검토 결정 Q4)이 이 이름으로 말한다
    assembler.noteInput(yamlFile, "설정 YAML");   // 쓰기 관문이 output 과 견준다(2026-11-07)
    assembler.setFlattenIncludes(flattenIncludes);
    if (!assembler.loadBaseModel(modelFile)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    if (!assembler.applyLoad(loadOp)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    for (const auto& msg : assembler.infoMessages)
        console.println(msg);

    if (!assembler.writeOutput(outputPrefix)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    console.println("[load] Done -> " + outputPrefix + ".k");
    return 0;
}

// Standalone boundary command
int runBoundary(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("boundary", tabLine));
            return 1;
        }
    }

    KooRemapper::YamlIn f(yamlFile, {}, {"direction"});   // 논리 줄 — 여러 줄 값과 여러 줄 목록을 한 줄로 읽는다
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    std::string configDir;
    size_t lastSlash = yamlFile.find_last_of("/\\");
    if (lastSlash != std::string::npos) configDir = yamlFile.substr(0, lastSlash);

    auto trim = [](const std::string& s) -> std::string {
        size_t a=0, b=s.size();
        while (a<b && std::isspace((unsigned char)s[a])) ++a;
        while (b>a && std::isspace((unsigned char)s[b-1])) --b;
        return s.substr(a,b-a);
    };
    auto countIndent = [](const std::string& s) -> int {
        int n=0; while (n<(int)s.size() && s[n]==' ') ++n; return n;
    };
    // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
    //   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
    auto stripQuotes = [](const std::string& s) -> std::string {
        return KooRemapper::yamlDecodeQuotedScalar(s);
    };

    std::string modelFile, outputFile;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    // D12(2026-12-03) — 맨 위 키와 목록 항목 키(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard topG("boundary", {"model", "flatten_includes", "output", "boundaries"});
    KooRemapper::YamlKeyGuard itemG("boundary", {"part", "dof", "select", "angle", "set_id", "dofx", "dofy", "dofz", "dofrx",
                                                 "dofry", "dofrz", "direction"});
    BoundaryOperation boundaryOp;
    bool inBoundariesList = false;
    int boundariesListIndent = 0;
    bool inBoundaryItem = false;

    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back()=='\r') ln.pop_back();
        int indent = countIndent(ln);
        std::string tr = trim(ln);
        if (tr.empty() || tr[0]=='#') continue;

        // Exit boundaries list
        if (inBoundariesList && indent <= boundariesListIndent && tr.substr(0,2) != "- ") {
            inBoundariesList = false;
            inBoundaryItem = false;
        }

        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = trim(tr.substr(0, cp));
        std::string val = stripQuotes(trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        if (!inBoundariesList) {
            if      (key == "model")  modelFile = val;
            else if (key == "flatten_includes") { bool ok = true; flattenIncludes = KooRemapper::yamlBoolValue(val, ok); if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)"); }
            else if (key == "output") outputFile = val;
            else if (key == "boundaries") {
                inBoundariesList = true;
                boundariesListIndent = indent;
            }
            else if (auto m = topG.check(key); !m.empty()) console.warning(m);   // D12
            continue;
        }

        // Boundary list item start
        if (inBoundariesList && tr.substr(0,2) == "- " && indent > boundariesListIndent) {
            boundaryOp.boundaries.push_back({});
            inBoundaryItem = true;
            std::string rest = trim(tr.substr(2));
            size_t rcp = rest.find(':');
            if (rcp == std::string::npos) continue;
            // ★대시 줄 키도 하위 줄과 같은 집합으로 읽는다(2026-12-13) — 예전엔 part · dof · select 만 읽어 첫 줄의 direction · angle ·
            //   set_id · dofx … 를 말없이 버렸다(direction 이 영벡터인 채 면을 골랐다). 아래 하위 키 처리로 넘긴다
            key = trim(rest.substr(0, rcp));
            val = stripQuotes(trim(KooRemapper::yamlStripComment(rest.substr(rcp+1))));
        }

        // Sub-keys of boundary item
        if (inBoundaryItem && !boundaryOp.boundaries.empty()) {
            auto& bc = boundaryOp.boundaries.back();
            if (auto m = itemG.check(key, "boundaries[] 항목"); !m.empty()) console.warning(m);   // D12
            if (key == "part") {
                KooRemapper::yamlPartRef(val, bc.pid, bc.partName);   // 값 전체가 정수면 PID · 아니면 이름(Q3 · U4)
            } else if (key == "dof") { bc.dof = val; bc.dofWritten = true; }
            else if (key == "select") bc.select = val;
            else if (key == "angle") { bc.angle = KooRemapper::yamlReal("angle", val); }
            else if (key == "set_id") { bc.setId = KooRemapper::yamlInt("set_id", val); }
            else if (key == "dofx") { bc.dofx = KooRemapper::yamlInt("dofx", val); bc.dofCells |= 1; }
            else if (key == "dofy") { bc.dofy = KooRemapper::yamlInt("dofy", val); bc.dofCells |= 2; }
            else if (key == "dofz") { bc.dofz = KooRemapper::yamlInt("dofz", val); bc.dofCells |= 4; }
            else if (key == "dofrx") { bc.dofrx = KooRemapper::yamlInt("dofrx", val); bc.dofCells |= 8; }
            else if (key == "dofry") { bc.dofry = KooRemapper::yamlInt("dofry", val); bc.dofCells |= 16; }
            else if (key == "dofrz") { bc.dofrz = KooRemapper::yamlInt("dofrz", val); bc.dofCells |= 32; }
            else if (key == "direction") {   // 괄호 목록 꼴로 수 셋(사용자 결정 Q5 — 그 밖 · 빈 목록 · 원소 수가 틀리면 rc 1 · 예전엔 말없이 버렸다)
                const std::vector<double> d = KooRemapper::yamlRealList("direction", val, 3);
                for (int di = 0; di < 3; ++di) bc.direction[di] = d[di];
            }
            continue;
        }
    }
    f.close();

    if (modelFile.empty()) { console.error("model not specified"); return 1; }
    // ★output 이 비면 예전엔 model 경로를 그대로 출력 이름으로 써 입력 모델을 그 자리에서 덮어썼다(rc 0 · 문서에 없다) — 다른 단독
    //   op(`rejectEmptyOutput`)과 같이 거절한다(2026-11-07 · 쓰기 관문)
    if (outputFile.empty()) {
        console.error("[boundary] output 이 비어 있습니다 — 입력 모델을 덮어쓰게 되므로 output 을 지정하세요 / "
                      "output not specified; it would overwrite the input model.");
        return 1;
    }

    // Resolve paths — YAML 폴더 기준(절대 경로는 그대로)
    modelFile  = KooRemapper::yamlResolvePath(configDir, modelFile);
    outputFile = KooRemapper::yamlResolvePath(configDir, outputFile);

    std::string outputPrefix = outputFile;
    if (outputPrefix.size() >= 2 && outputPrefix.substr(outputPrefix.size()-2) == ".k")
        outputPrefix = outputPrefix.substr(0, outputPrefix.size()-2);

    if (boundaryOp.boundaries.empty()) { console.error("[boundary] 'boundaries' list is empty"); return 1; }   // load 와 같다(2026-12-23 — 예전엔 구속 없는 덱 · rc 0)

    console.println("[boundary] Model: " + modelFile);
    console.println("[boundary] Output: " + outputPrefix + ".k");
    console.println("[boundary] Boundary cases: " + std::to_string(boundaryOp.boundaries.size()));

    ModelAssembler assembler;
    assembler.setOpLabel("boundary");   // 쓰기 앞 겹친 번호 관문(검토 결정 Q4)이 이 이름으로 말한다
    assembler.noteInput(yamlFile, "설정 YAML");   // 쓰기 관문이 output 과 견준다(2026-11-07)
    assembler.setFlattenIncludes(flattenIncludes);
    if (!assembler.loadBaseModel(modelFile)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    if (!assembler.applyBoundary(boundaryOp)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    for (const auto& msg : assembler.infoMessages)
        console.println(msg);

    if (!assembler.writeOutput(outputPrefix)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    console.println("[boundary] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone RBE command ──────────────────────────────────────────────────
int runRbe(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("rbe", tabLine));
            return 1;
        }
    }

    KooRemapper::YamlIn f(yamlFile, {}, {"direction"});   // 논리 줄 — 여러 줄 값과 여러 줄 목록을 한 줄로 읽는다
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    std::string configDir;
    size_t lastSlash = yamlFile.find_last_of("/\\");
    if (lastSlash != std::string::npos) configDir = yamlFile.substr(0, lastSlash);

    auto trim = [](const std::string& s) -> std::string {
        size_t a=0, b=s.size();
        while (a<b && std::isspace((unsigned char)s[a])) ++a;
        while (b>a && std::isspace((unsigned char)s[b-1])) --b;
        return s.substr(a,b-a);
    };
    auto countIndent = [](const std::string& s) -> int {
        int n=0; while (n<(int)s.size() && s[n]==' ') ++n; return n;
    };
    // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
    //   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
    auto stripQuotes = [](const std::string& s) -> std::string {
        return KooRemapper::yamlDecodeQuotedScalar(s);
    };

    std::string modelFile, outputFile;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    // D12(2026-12-03) — 맨 위 키와 목록 항목 키(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard topG("rbe", {"model", "flatten_includes", "output", "rbe"});
    KooRemapper::YamlKeyGuard itemG("rbe", {"part", "select", "type", "mode", "angle", "direction"});
    RbeOperation rbeOp;
    bool inRbeList = false;
    int rbeListIndent = 0;
    bool inRbeItem = false;

    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back()=='\r') ln.pop_back();
        int indent = countIndent(ln);
        std::string tr = trim(ln);
        if (tr.empty() || tr[0]=='#') continue;

        // Exit rbe list
        if (inRbeList && indent <= rbeListIndent && tr.substr(0,2) != "- ") {
            inRbeList = false;
            inRbeItem = false;
        }

        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = trim(tr.substr(0, cp));
        std::string val = stripQuotes(trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        if (!inRbeList) {
            if      (key == "model")  modelFile = val;
            else if (key == "flatten_includes") { bool ok = true; flattenIncludes = KooRemapper::yamlBoolValue(val, ok); if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)"); }
            else if (key == "output") outputFile = val;
            else if (key == "rbe") {
                inRbeList = true;
                rbeListIndent = indent;
            }
            else if (auto m = topG.check(key); !m.empty()) console.warning(m);   // D12
            continue;
        }

        // RBE list item start
        if (inRbeList && tr.substr(0,2) == "- " && indent > rbeListIndent) {
            rbeOp.constraints.push_back({});
            inRbeItem = true;
            std::string rest = trim(tr.substr(2));
            size_t rcp = rest.find(':');
            if (rcp == std::string::npos) continue;
            // ★대시 줄 키도 하위 줄과 같은 집합으로 읽는다(2026-12-13) — 예전엔 part · select · type · mode 만 읽어 첫 줄의 direction ·
            //   angle 을 말없이 버렸다. 아래 하위 키 처리로 넘긴다
            key = trim(rest.substr(0, rcp));
            val = stripQuotes(trim(KooRemapper::yamlStripComment(rest.substr(rcp+1))));
        }

        // Sub-keys of rbe item
        if (inRbeItem && !rbeOp.constraints.empty()) {
            auto& rc = rbeOp.constraints.back();
            if (auto m = itemG.check(key, "rbe[] 항목"); !m.empty()) console.warning(m);   // D12
            if (key == "part") {
                KooRemapper::yamlPartRef(val, rc.pid, rc.partName);   // 값 전체가 정수면 PID · 아니면 이름(Q3 · U4)
            } else if (key == "select") rc.select = val;
            else if (key == "type") rc.type = val;
            else if (key == "mode") rc.mode = val;
            else if (key == "angle") { rc.angle = KooRemapper::yamlReal("angle", val); }
            else if (key == "direction") {   // 괄호 목록 꼴로 수 셋(사용자 결정 Q5 — 그 밖 · 빈 목록 · 원소 수가 틀리면 rc 1 · 예전엔 말없이 버렸다)
                const std::vector<double> d = KooRemapper::yamlRealList("direction", val, 3);
                for (int di = 0; di < 3; ++di) rc.direction[di] = d[di];
            }
            continue;
        }
    }
    f.close();

    if (modelFile.empty()) { console.error("model not specified"); return 1; }
    // ★output 이 비면 예전엔 model 경로를 그대로 출력 이름으로 써 입력 모델을 그 자리에서 덮어썼다(rc 0 · 문서에 없다) — 다른 단독
    //   op(`rejectEmptyOutput`)과 같이 거절한다(2026-11-07 · 쓰기 관문)
    if (outputFile.empty()) {
        console.error("[rbe] output 이 비어 있습니다 — 입력 모델을 덮어쓰게 되므로 output 을 지정하세요 / "
                      "output not specified; it would overwrite the input model.");
        return 1;
    }

    // Resolve paths — YAML 폴더 기준(절대 경로는 그대로)
    modelFile  = KooRemapper::yamlResolvePath(configDir, modelFile);
    outputFile = KooRemapper::yamlResolvePath(configDir, outputFile);

    std::string outputPrefix = outputFile;
    if (outputPrefix.size() >= 2 && outputPrefix.substr(outputPrefix.size()-2) == ".k")
        outputPrefix = outputPrefix.substr(0, outputPrefix.size()-2);

    if (rbeOp.constraints.empty()) { console.error("[rbe] 'rbe' list is empty"); return 1; }   // load 와 같다(2026-12-23 — 예전엔 강체 요소 없는 덱 · rc 0)

    console.println("[rbe] Model: " + modelFile);
    console.println("[rbe] Output: " + outputPrefix + ".k");
    console.println("[rbe] Constraints: " + std::to_string(rbeOp.constraints.size()));

    ModelAssembler assembler;
    assembler.setOpLabel("rbe");   // 쓰기 앞 겹친 번호 관문(검토 결정 Q4)이 이 이름으로 말한다
    assembler.noteInput(yamlFile, "설정 YAML");   // 쓰기 관문이 output 과 견준다(2026-11-07)
    assembler.setFlattenIncludes(flattenIncludes);
    if (!assembler.loadBaseModel(modelFile)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    if (!assembler.applyRbe(rbeOp)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    for (const auto& msg : assembler.infoMessages)
        console.println(msg);

    if (!assembler.writeOutput(outputPrefix)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    console.println("[rbe] Done -> " + outputPrefix + ".k");
    return 0;
}
