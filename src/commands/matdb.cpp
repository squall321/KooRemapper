#include "matdb.h"
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "assembly/AssemblyConfig.h"
#include "assembly/ModelAssembler.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "commands/pid_block.h"   // target_pid · target_pids 읽기

#include <string>
#include <fstream>
#include <cctype>
#include <algorithm>
#include <vector>
#include <iterator>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/matdb]]

using KooRemapper::ConsoleOutput;
using KooRemapper::MatdbOperation;
using KooRemapper::ModelAssembler;

int runMatdb(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("matdb", tabLine));
            return 1;
        }
    }
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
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
    MatdbOperation op;
    bool inMaterialsList = false;
    int materialsIndent = 0;
    bool inMaterialItem = false;
    int materialItemIndent = 0;
    // D12(2026-12-03) — 맨 위 키와 materials[] 항목 키(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    PidPick pick;
    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    pidBlock.emptyIsError = true;
    KooRemapper::YamlKeyGuard topG("matdb", {"model", "flatten_includes", "output", "target_pid", "target_pids", "database", "mat_type", "thermal",
        "damping_alpha_scale", "damping_alpha_floor", "damping_apply_to_all_parts", "damping_target_freq_hz", "damping_freq_hz",
        "damping_preset", "materials"});
    KooRemapper::YamlKeyGuard ruleG("matdb", {"match", "match_part", "mid", "mat_type", "thermal"});

    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back()=='\r') ln.pop_back();
        int indent = countIndent(ln);
        std::string tr = trim(ln);
        if (tr.empty() || tr[0]=='#') continue;
        if (pidBlock.take(ln, tr, pick, "matdb", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄

        if (inMaterialsList && indent <= materialsIndent && tr.substr(0,2) != "- ") {
            inMaterialsList = false;
            inMaterialItem = false;
        }

        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = trim(tr.substr(0, cp));
        std::string val = stripQuotes(trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        if (!inMaterialsList) {
            if      (key == "model")    modelFile = val;
            else if (key == "flatten_includes") { bool ok = true; flattenIncludes = KooRemapper::yamlBoolValue(val, ok); if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)"); }
            else if (key == "output")   outputFile = val;
            else if (readTargetPid(key, val, pick, pidBlock, ln, tr)) {}
            else if (key == "database") op.databasePath = val;
            else if (key == "mat_type") op.globalMatType = val;
            else if (key == "thermal")  op.globalThermal = KooRemapper::yamlBool(key, val, op.globalThermal);
            // 수 칸은 값 전체가 수일 때만 받는다(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1 · 예전엔 try { std::stod }
            //   catch(...) {} 가 「1,5」 를 1 로 · 못 읽은 값을 기본값으로 떨어뜨렸다)
            else if (key == "damping_alpha_scale") {
                op.dampingAlphaScale = KooRemapper::yamlReal("damping_alpha_scale", val);
            }
            else if (key == "damping_alpha_floor") {
                op.dampingAlphaFloor = KooRemapper::yamlReal("damping_alpha_floor", val);
            }
            else if (key == "damping_apply_to_all_parts") {
                op.dampingApplyToAllParts = KooRemapper::yamlBool(key, val, op.dampingApplyToAllParts);
            }
            else if (key == "damping_target_freq_hz" || key == "damping_freq_hz") {
                op.dampingTargetFreqHz = KooRemapper::yamlReal(key, val);
            }
            else if (key == "damping_preset") {
                op.dampingPreset = val;
            }
            else if (key == "materials") {
                inMaterialsList = true;
                materialsIndent = indent;
            }
            else if (auto m = topG.check(key); !m.empty()) console.warning(m);   // D12
        }

        if (inMaterialsList) {
            if (tr.substr(0, 2) == "- " && indent > materialsIndent) {
                op.rules.push_back({});
                inMaterialItem = true;
                materialItemIndent = indent;
                std::string rest = trim(tr.substr(2));
                size_t rcp = rest.find(':');
                if (rcp != std::string::npos) {
                    std::string rk = trim(rest.substr(0, rcp));
                    std::string rv = stripQuotes(trim(KooRemapper::yamlStripComment(rest.substr(rcp+1))));
                    auto& rule = op.rules.back();
                    if      (rk == "match")      rule.match = rv;
                    else if (rk == "match_part") rule.matchPart = rv;
                    else if (rk == "mid")        { rule.mid = KooRemapper::yamlInt("mid", rv); }
                    else if (rk == "mat_type")   rule.matType = rv;
                    else if (rk == "thermal")  { if (!KooRemapper::yamlBlank(rv)) rule.thermalOverride = KooRemapper::yamlBool(rk, rv, false) ? 1 : 0; }
                    else if (auto m = ruleG.check(rk, "materials[] 항목"); !m.empty()) console.warning(m);   // D12
                }
            } else if (inMaterialItem && indent > materialItemIndent) {
                auto& rule = op.rules.back();
                if      (key == "match")      rule.match = val;
                else if (key == "match_part") rule.matchPart = val;
                else if (key == "mid")        { rule.mid = KooRemapper::yamlInt("mid", val); }
                else if (key == "mat_type")   rule.matType = val;
                else if (key == "thermal")  { if (!KooRemapper::yamlBlank(val)) rule.thermalOverride = KooRemapper::yamlBool(key, val, false) ? 1 : 0; }
                else if (auto m = ruleG.check(key, "materials[] 항목"); !m.empty()) console.warning(m);   // D12
            }
        }
    }
    f.close();
    if (!pidBlock.finish("matdb", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 · 빈 값 — rc 1
    op.targetPids = pick.list();

    if (modelFile.empty()) { console.error("[matdb] 'model' not specified"); return 1; }
    if (outputFile.empty()) { console.error("[matdb] 'output' not specified"); return 1; }

    modelFile = KooRemapper::yamlResolvePath(configDir, modelFile);   // YAML 폴더 기준(절대 경로는 그대로)

    std::string outputPrefix = outputFile;
    if (outputPrefix.size() > 2 && outputPrefix.substr(outputPrefix.size()-2) == ".k")
        outputPrefix = outputPrefix.substr(0, outputPrefix.size()-2);
    outputPrefix = KooRemapper::yamlResolvePath(configDir, outputPrefix);

    console.println("[matdb] Model: " + modelFile);
    console.println("[matdb] Output: " + outputPrefix + ".k");
    if (!op.globalMatType.empty())
        console.println("[matdb] Global mat type: " + op.globalMatType);
    else
        console.println("[matdb] Mat type: per-rule (no global default)");
    console.println("[matdb] Thermal: " + std::string(op.globalThermal ? "ON" : "OFF"));
    if (!op.rules.empty())
        console.println("[matdb] Material rules: " + std::to_string(op.rules.size()));

    ModelAssembler assembler;
    assembler.noteInput(yamlFile, "설정 YAML");   // 쓰기 관문(writeOutput)이 output 과 견준다(2026-11-07)
    assembler.setFlattenIncludes(flattenIncludes);
    if (!assembler.loadRawOnly(modelFile)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelFile); !w.empty()) console.warning(w);

    if (!assembler.applyMatdb(op, configDir)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    for (const auto& msg : assembler.infoMessages)
        console.println(msg);

    if (!assembler.writeOutput(outputPrefix)) {
        console.error(assembler.getErrorMessage());
        return 1;
    }

    console.println("[matdb] Done -> " + outputPrefix + ".k");
    return 0;
}

int runMatdbList(const std::string& dbPath, ConsoleOutput& console) {
    std::ifstream f(dbPath);
    if (!f.is_open()) {
        console.error("[matdb list] Cannot open: " + dbPath);
        return 1;
    }
    std::string content((std::istreambuf_iterator<char>(f)),
                         std::istreambuf_iterator<char>());
    f.close();

    console.println("[matdb list] Database: " + dbPath);
    console.println("");

    // Simple JSON scan: find "materials" → each MID entry
    // Look for patterns: "MID": { ... "tag": "...", "category": "...",
    //   "mat_type": "...", "cards_structural": { "TYPE1": ..., "TYPE2": ... } }
    size_t pos = content.find("\"materials\"");
    if (pos == std::string::npos) {
        console.error("[matdb list] No 'materials' section found");
        return 1;
    }

    // Scan for "N": { entries
    struct MatEntry {
        int mid;
        std::string tag, category, matType;
        std::vector<std::string> variants;
    };
    std::vector<MatEntry> entries;

    auto findStr = [&](size_t from, const std::string& key) -> std::string {
        std::string pat = "\"" + key + "\"";
        size_t p = content.find(pat, from);
        if (p == std::string::npos || p > from + 5000) return "";
        p = content.find(':', p);
        if (p == std::string::npos) return "";
        p = content.find('"', p + 1);
        if (p == std::string::npos) return "";
        size_t e = content.find('"', p + 1);
        if (e == std::string::npos) return "";
        return content.substr(p + 1, e - p - 1);
    };

    // Find each "N": { where N is a number (MID)
    size_t search = pos;
    while (true) {
        size_t q1 = content.find('"', search);
        if (q1 == std::string::npos) break;
        size_t q2 = content.find('"', q1 + 1);
        if (q2 == std::string::npos) break;
        std::string midStr = content.substr(q1 + 1, q2 - q1 - 1);
        search = q2 + 1;

        // Check if it's a number
        bool isNum = !midStr.empty();
        for (char c : midStr) if (!std::isdigit(c)) { isNum = false; break; }
        if (!isNum) continue;

        // Check next non-space is ':'
        size_t col = content.find_first_not_of(" \t\n\r", search);
        if (col == std::string::npos || content[col] != ':') continue;
        size_t brace = content.find('{', col);
        if (brace == std::string::npos) continue;

        MatEntry e;
        e.mid = std::stoi(midStr);
        e.tag = findStr(brace, "tag");
        e.category = findStr(brace, "category");
        e.matType = findStr(brace, "mat_type");

        // Find cards_structural keys
        size_t cs = content.find("\"cards_structural\"", brace);
        if (cs != std::string::npos && cs < brace + 5000) {
            size_t cb = content.find('{', cs);
            size_t ce = content.find('}', cb);
            if (cb != std::string::npos && ce != std::string::npos) {
                std::string block = content.substr(cb, ce - cb);
                size_t vs = 0;
                while (true) {
                    size_t vq1 = block.find('"', vs);
                    if (vq1 == std::string::npos) break;
                    size_t vq2 = block.find('"', vq1 + 1);
                    if (vq2 == std::string::npos) break;
                    std::string vname = block.substr(vq1 + 1, vq2 - vq1 - 1);
                    vs = vq2 + 1;
                    // Check it's a key (followed by :)
                    size_t vc = block.find_first_not_of(" \t", vs);
                    if (vc < block.size() && block[vc] == ':') {
                        e.variants.push_back(vname);
                        // Skip the value (find next key)
                        vs = block.find('"', vc);
                        if (vs == std::string::npos) break;
                    }
                }
            }
        }

        if (e.mid > 0) entries.push_back(e);
        search = brace + 1;
    }

    // Sort and print
    std::sort(entries.begin(), entries.end(),
              [](const MatEntry& a, const MatEntry& b) { return a.mid < b.mid; });

    char buf[256];
    console.println("  MID  Tag                          Category    Primary              Variants");
    console.println("  ---  ---------------------------  ----------  -------------------  --------");
    for (auto& e : entries) {
        std::string vars;
        for (auto& v : e.variants) {
            if (!vars.empty()) vars += ", ";
            vars += v;
        }
        snprintf(buf, sizeof(buf), "  %3d  %-28s %-11s %-20s %s",
                 e.mid, e.tag.c_str(), e.category.c_str(), e.matType.c_str(), vars.c_str());
        console.println(buf);
    }
    console.println("");
    snprintf(buf, sizeof(buf), "  Total: %d materials", (int)entries.size());
    console.println(buf);
    return 0;
}
