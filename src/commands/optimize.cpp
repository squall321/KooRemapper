#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙(들여 쓴 `*` 줄은 데이터 · 3차 6판)
#include "optimize.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/DeckWriter.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "contact_helpers.h"
#include "kw_util.h"
#include "cli/ConsoleOutput.h"
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include <set>
#include <cstdio>
#include <cmath>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/optimize]]

using namespace KooRemapper;

// ── opt_* helpers ─────────────────────────────────────────────────────────────

static bool opt_contactInvolvesPid(const ContactDef& ct,
                                    const std::set<int>& targetPids,
                                    const std::vector<SetDef>& sets,
                                    bool* unknown = nullptr) {
    auto checkSide = [&](int sid, int styp) -> bool {
        if (styp == 3) {
            return targetPids.count(sid) > 0;
        } else if (styp == 2) {
            // 이 op 은 메시를 안 읽으므로 `_GENERATE` 범위를 덱에 정의된 ID 로 좁힐 수 없다. 다행히
            // 물음은 "대상 파트가 이 세트에 드나" 뿐이라 **범위만으로 답할 수 있다** — 그래서 포함
            // 판정(`ct_setHas`)을 쓴다. `_ADD`·`_INTERSECT`·`_COLLECT` 도 따라간다(예전엔 `_ADD` 세트를
            // 가리키는 접촉이 말없이 빠졌다). 답을 못 하면(-1) 건드리지 않고 그 사실을 알린다.
            for (int pid : targetPids) {
                const int h = ct_setHas(sets, sid, "PART", pid);
                if (h == 1) return true;
                if (h == -1 && unknown) *unknown = true;
            }
        }
        return false;
    };
    return checkSide(ct.ssid, ct.sstyp) || checkSide(ct.msid, ct.mstyp);
}

static int opt_patchControlField(std::vector<std::string>& lines,
                                  const std::string& keyword,
                                  int fieldPos, int fieldWidth,
                                  const std::string& newVal) {
    bool inBlock = false, hasTitle = false, titleDone = false;
    for (auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            std::string up = kw_upper(tr);
            inBlock = (up.rfind(keyword, 0) == 0);
            hasTitle = (up.find("_TITLE") != std::string::npos);
            titleDone = false;
            continue;
        }
        if (!inBlock || tr[0] == '$') continue;
        if (hasTitle && !titleDone) { titleDone = true; continue; }
        std::string curVal;
        if ((int)ln.size() > fieldPos) {
            int end = std::min((int)ln.size(), fieldPos + fieldWidth);
            curVal = kw_trim(ln.substr(fieldPos, end - fieldPos));
        }
        if (curVal == kw_trim(newVal)) return 1;
        ln = kw_setField(ln, fieldPos, fieldWidth, newVal);
        return 2;
    }
    return 0;
}

static bool opt_hasKeyword(const std::vector<std::string>& lines, const std::string& keyword) {
    for (const auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            if (kw_upper(tr).rfind(keyword, 0) == 0) return true;
        }
    }
    return false;
}

static std::string opt_readControlField(const std::vector<std::string>& lines,
                                         const std::string& keyword,
                                         int fieldPos, int fieldWidth) {
    bool inBlock = false, hasTitle = false, titleDone = false;
    for (const auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            std::string up = kw_upper(tr);
            inBlock = (up.rfind(keyword, 0) == 0);
            hasTitle = (up.find("_TITLE") != std::string::npos);
            titleDone = false;
            continue;
        }
        if (!inBlock || tr[0] == '$') continue;
        if (hasTitle && !titleDone) { titleDone = true; continue; }
        if ((int)ln.size() > fieldPos) {
            int end = std::min((int)ln.size(), fieldPos + fieldWidth);
            return kw_trim(ln.substr(fieldPos, end - fieldPos));
        }
        return "";
    }
    return "";
}

static bool opt_isImplicit(const std::vector<std::string>& lines) {
    for (const auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            if (kw_upper(tr).rfind("*CONTROL_IMPLICIT", 0) == 0) return true;
        }
    }
    return false;
}

std::vector<std::string> opt_applyRubber(std::vector<std::string>& lines,
                                          const OptimizeConfig& cfg) {
    std::vector<std::string> msgs;
    std::set<int> targetPids(cfg.pids.begin(), cfg.pids.end());

    bool isImplicit;
    if (cfg.analysisType == "implicit") {
        isImplicit = true;
        msgs.push_back("[optimize] Analysis type: implicit (specified)");
    } else if (cfg.analysisType == "explicit") {
        isImplicit = false;
        msgs.push_back("[optimize] Analysis type: explicit (specified)");
    } else {
        isImplicit = opt_isImplicit(lines);
        msgs.push_back(std::string("[optimize] Analysis type: ") +
                       (isImplicit ? "implicit" : "explicit") + " (auto-detected)");
    }

    // 1. CONTROL_ACCURACY: INN=4
    {
        int r = opt_patchControlField(lines, "*CONTROL_ACCURACY", 10, 10, "4");
        if (r == 0) {
            kw_insertBeforeEnd(lines,
                "*CONTROL_ACCURACY\n"
                "$      OSU       INN    PIDOSU\n"
                "         0         4");
            msgs.push_back("[optimize] *CONTROL_ACCURACY: INN=4 (inserted)");
        } else if (r == 2) {
            msgs.push_back("[optimize] *CONTROL_ACCURACY: INN=4 (modified)");
        } else {
            msgs.push_back("[optimize] *CONTROL_ACCURACY: INN=4 (OK)");
        }
    }

    // 2. CONTROL_ENERGY: HGEN=2, RWEN=2, SLNTEN=2, RYLEN=2
    {
        if (!opt_hasKeyword(lines, "*CONTROL_ENERGY")) {
            kw_insertBeforeEnd(lines,
                "*CONTROL_ENERGY\n"
                "$     HGEN      RWEN    SLNTEN     RYLEN\n"
                "         2         2         2         2");
            msgs.push_back("[optimize] *CONTROL_ENERGY: HGEN=2,RWEN=2,SLNTEN=2,RYLEN=2 (inserted)");
        } else {
            bool anyMod = false;
            if (opt_patchControlField(lines, "*CONTROL_ENERGY",  0, 10, "2")==2) anyMod=true;
            if (opt_patchControlField(lines, "*CONTROL_ENERGY", 10, 10, "2")==2) anyMod=true;
            if (opt_patchControlField(lines, "*CONTROL_ENERGY", 20, 10, "2")==2) anyMod=true;
            if (opt_patchControlField(lines, "*CONTROL_ENERGY", 30, 10, "2")==2) anyMod=true;
            msgs.push_back(std::string("[optimize] *CONTROL_ENERGY: HGEN=2,RWEN=2,SLNTEN=2,RYLEN=2 (") +
                           (anyMod ? "modified)" : "OK)"));
        }
    }

    // 3. CONTROL_TIMESTEP: TSSFAC — explicit only
    if (!isImplicit) {
        char buf[16];
        snprintf(buf, sizeof(buf), "%10.6f", cfg.tssfac);
        std::string tssfacStr(buf);

        if (!opt_hasKeyword(lines, "*CONTROL_TIMESTEP")) {
            kw_insertBeforeEnd(lines,
                "*CONTROL_TIMESTEP\n"
                "$   DTINIT    TSSFAC      ISDO    TSLIMT     DT2MS      LCTM     ERODE     MS1ST\n"
                "       0.0" + tssfacStr + "         0       0.0       0.0         0         0         0");
            msgs.push_back("[optimize] *CONTROL_TIMESTEP: TSSFAC=" + kw_trim(tssfacStr) + " (inserted)");
        } else {
            std::string oldVal = opt_readControlField(lines, "*CONTROL_TIMESTEP", 10, 10);
            int r = opt_patchControlField(lines, "*CONTROL_TIMESTEP", 10, 10, kw_trim(tssfacStr));
            if (r == 2)
                msgs.push_back("[optimize] *CONTROL_TIMESTEP: TSSFAC=" + kw_trim(tssfacStr) + " (was " + oldVal + ")");
            else
                msgs.push_back("[optimize] *CONTROL_TIMESTEP: TSSFAC=" + kw_trim(tssfacStr) + " (OK)");
        }

        std::string dt2ms = opt_readControlField(lines, "*CONTROL_TIMESTEP", 40, 10);
        if (!dt2ms.empty()) {
            double dt2msVal = 0;
            try { dt2msVal = std::stod(dt2ms); } catch(...) {}
            if (dt2msVal != 0.0)
                msgs.push_back("[optimize] WARNING: DT2MS=" + dt2ms + " (dynamic impact requires DT2MS=0)");
        }
    } else {
        msgs.push_back("[optimize] *CONTROL_TIMESTEP: TSSFAC skipped (implicit — use CONTROL_IMPLICIT_AUTO dt0/dtmax)");
    }

    // 4. CONTROL_BULK_VISCOSITY: warning only, explicit only
    if (!isImplicit) {
        if (opt_hasKeyword(lines, "*CONTROL_BULK_VISCOSITY")) {
            std::string q1s = opt_readControlField(lines, "*CONTROL_BULK_VISCOSITY", 0, 10);
            std::string q2s = opt_readControlField(lines, "*CONTROL_BULK_VISCOSITY", 10, 10);
            double q1v = 1.5, q2v = 0.06;
            try { q1v = std::stod(q1s); } catch(...) {}
            try { q2v = std::stod(q2s); } catch(...) {}
            if (std::abs(q1v - 1.5) < 0.01 && std::abs(q2v - 0.06) < 0.001) {
                msgs.push_back("[optimize] *CONTROL_BULK_VISCOSITY: Q1=1.5, Q2=0.06 (OK)");
            } else {
                char wbuf[128];
                snprintf(wbuf, sizeof(wbuf),
                    "[optimize] WARNING: *CONTROL_BULK_VISCOSITY Q1=%.2f Q2=%.3f (recommended: Q1=1.5, Q2=0.06)", q1v, q2v);
                msgs.push_back(std::string(wbuf));
            }
        } else {
            msgs.push_back("[optimize] *CONTROL_BULK_VISCOSITY: not present (LS-DYNA defaults apply)");
        }
    } else {
        msgs.push_back("[optimize] *CONTROL_BULK_VISCOSITY: skipped (implicit — not applicable)");
    }

    // 5. CONTACT: SOFT=0, SBOPT=2.0 for target PIDs
    if (!targetPids.empty()) {
        auto contacts = ct_parseContacts(lines);
        auto sets = ct_parseSets(lines);
        int modCount = 0;

        for (const auto& ct : contacts) {
            bool unknown = false;
            if (!opt_contactInvolvesPid(ct, targetPids, sets, &unknown)) {
                if (unknown)
                    msgs.push_back("[optimize] *CONTACT[" + std::to_string(ct.index) + "]: 세트를 풀지 "
                                   "못해 대상 파트가 드는지 모른다 — 건드리지 않았다");
                continue;
            }

            // Card A 는 **파서가 찾은 자리**로 고친다 — 직접 세지 않는다(`ContactDef::optLines`).
            // ⚠ 예전엔 여기서 줄을 셌다. `_TITLE` 만 보다가 `_ID` 접촉의 Card 3 을 Card A 로 알고 SOFT=0 을 SFSA 칸에,
            //   SBOPT=2 를 SFSAT 칸에 썼고(10-23 `fe82dd3`), 그 뒤에도 `_MPP` 의 MPP 1 · TIEBREAK Card 4 · THRM 1 · 빈 줄을
            //   몰라 다른 카드를 Card A 로 고칠 수 있었다. 보고는 늘 「SOFT=1->0 · SBOPT=1->2」 였다.
            if (!ct.layoutKnown) {
                msgs.push_back("[optimize] *CONTACT[" + std::to_string(ct.index) + "]: 선택 카드 자리를 확정할 수 없다(" +
                               ct.layoutWhy + ") — 건드리지 않았다");
                continue;
            }
            // Card A 가 없으면 SOFT 0 · SBOPT 2(기본)라 바꿀 것이 없다.
            if (ct.hasCardA && !ct.optLines.empty()) {
                const int i = ct.optLines[0];
                bool modified = false;
                char buf[16];

                auto softToks = kw_tok10(lines[i], ct.cw);
                int curSoft = 0;
                if (!softToks.empty()) try { curSoft = std::stoi(softToks[0]); } catch(...) {}
                if (curSoft != 0) {
                    lines[i] = kw_setField(lines[i], 0, ct.cw, "0");
                    modified = true;
                    snprintf(buf, sizeof(buf), "SOFT=%d->0", curSoft);
                    msgs.push_back("[optimize] CONTACT #" + std::to_string(ct.index) + ": " + buf);
                }

                int curSbopt = 2;
                if (softToks.size() >= 5) try { curSbopt = std::stoi(softToks[4]); } catch(...) {}
                if (curSbopt == 1) {
                    lines[i] = kw_setField(lines[i], 4 * ct.cw, ct.cw, "2");
                    modified = true;
                    msgs.push_back("[optimize] CONTACT #" + std::to_string(ct.index) + ": SBOPT=1->2");
                }

                if (modified) modCount++;
            }

            if (!ct.hasCardA && ct.soft != 0) {
                msgs.push_back("[optimize] CONTACT #" + std::to_string(ct.index) +
                               ": no Card A found, cannot set SOFT/SBOPT");
            }
        }

        for (const auto& ct : contacts) {
            if (ct.sstyp == 0 && ct.mstyp == 0) continue;
            bool hasPid = false;
            if (ct.sstyp == 3 && targetPids.count(ct.ssid)) hasPid = true;
            if (ct.mstyp == 3 && targetPids.count(ct.msid)) hasPid = true;
            if (!hasPid) continue;
            if (ct.sstyp == 0 || ct.mstyp == 0)
                msgs.push_back("[optimize] WARNING: CONTACT #" + std::to_string(ct.index) +
                               " has SSTYP=0 side - SOFT/SBOPT not verified");
        }

        if (modCount > 0)
            msgs.push_back("[optimize] " + std::to_string(modCount) + " contact(s) modified");
    }

    return msgs;
}

int runOptimize(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("optimize", tabLine));
            return 1;
        }
    }
    // Parse YAML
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
    // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
    //   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
    auto stripQuotes = [](const std::string& s) -> std::string {
        return KooRemapper::yamlDecodeQuotedScalar(s);
    };

    std::string modelFile, outputFile;
    OptimizeConfig cfg;
    cfg.mode = "rubber";  // default
    bool inPidsBlock = false;
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard keyGuard("optimize", {"model", "output", "optimize", "tssfac", "analysis_type", "pid", "pids"});

    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back()=='\r') ln.pop_back();
        std::string tr = trim(ln);
        if (tr.empty() || tr[0]=='#') continue;
        // 'pids:' 아래 '- 1' 블록 목록 — 예전엔 ':' 가 없는 줄이라 건너뛰어 인라인 [..] 만 먹었다
        if (inPidsBlock && tr[0]=='-') {
            std::string t = stripQuotes(trim(KooRemapper::yamlStripComment(tr.substr(1))));
            cfg.pids.push_back(KooRemapper::yamlInt("pids", t));   // 칸마다 정수 전체 · 값 없는 대시 줄도 rc 1(Q3 · U4 · 검토 결정 Q6 — 예전엔 버렸다)
            continue;
        }
        inPidsBlock = false;
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = trim(tr.substr(0, cp));
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
        // 예전엔 따옴표를 떼지 않아 optimize: "rubber" 가 Unknown mode, output: "x.k" 가 '"x.k"' 파일이 됐다
        std::string val = stripQuotes(trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        if      (key == "model")    modelFile = val;
        else if (key == "output")   outputFile = val;
        else if (key == "optimize")      cfg.mode = val;
        // 수 칸 — 값 전체가 수일 때만(사용자 결정 Q3 · U4 · 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1 — 예전엔 「1,5」 를 1 로 · 못 읽으면 기본값)
        else if (key == "tssfac")        { cfg.tssfac = KooRemapper::yamlReal("tssfac", val); }
        else if (key == "analysis_type") cfg.analysisType = val;
        // 예전엔 try/catch 밖 stoi 라 'pid: abc' 가 '[ERROR] Unhandled error: stoi' 로 끝났다
        else if (key == "pid") {
            cfg.pids = { KooRemapper::yamlInt("pid", val) };   // 「1.5」 · 「2x」 도 rc 1(예전 std::stoi 는 앞머리 수 1 · 2 를 받았다)
        }
        else if (key == "pids") {
            if (val.empty()) inPidsBlock = true;
            std::string lv = val;
            if (!lv.empty() && lv.front()=='[') lv = lv.substr(1);
            if (!lv.empty() && lv.back()==']') lv.pop_back();
            std::istringstream ss(lv); std::string tok;
            std::vector<std::string> cells;
            while (std::getline(ss, tok, ',')) cells.push_back(trim(tok));
            if (cells.size() > 1 && cells.back().empty()) cells.pop_back();   // 끝 쉼표(`[1, 2, ]`) 뒤는 칸이 아니다(YAML 흐름 목록 규칙)
            for (const auto& t : cells)
                cfg.pids.push_back(KooRemapper::yamlInt("pids", t));   // 빈 칸(`[1, , 2]`)도 rc 1(검토 결정 Q6 — 예전엔 건너뛰었다)
        }
    }

    if (modelFile.empty())  { console.error("optimize YAML: 'model' not specified");  return 1; }
    if (outputFile.empty()) { console.error("optimize YAML: 'output' not specified"); return 1; }

    // Resolve paths relative to configDir
    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    std::string modelPath = resolvePath(modelFile);
    std::string outputPath = resolvePath(outputFile);
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드와 같은 파일이면 열기 전에 거절한다
    if (KooRemapper::output_guard::refuse("optimize", {outputPath}, KooRemapper::output_guard::configAndModel(yamlFile, modelPath), console)) return 1;

    console.println("[optimize] Mode   : " + cfg.mode);
    console.println("[optimize] Model  : " + modelPath);
    console.println("[optimize] Output : " + outputPath);
    if (!cfg.pids.empty()) {
        std::string pidStr;
        for (int pid : cfg.pids) {
            if (!pidStr.empty()) pidStr += ", ";
            pidStr += std::to_string(pid);
        }
        console.println("[optimize] PIDs   : " + pidStr);
    }

    // Read model
    std::vector<std::string> lines;
    {
        std::ifstream mf(modelPath);
        if (!mf.is_open()) { console.error("Cannot open model: " + modelPath); return 1; }
        KooRemapper::yamlSkipBOM(mf);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
        std::string l;
        while (std::getline(mf, l)) {
            if (!l.empty() && l.back()=='\r') l.pop_back();
            lines.push_back(l);
        }
    }

    // Apply optimization
    std::vector<std::string> msgs;
    if (cfg.mode == "rubber") {
        msgs = opt_applyRubber(lines, cfg);
    } else {
        console.error("Unknown optimize mode: " + cfg.mode);
        return 1;
    }

    for (const auto& m : msgs) console.println(m);

    // Write output
    {
        KooRemapper::DeckWriter fout_w(outputPath, KooRemapper::deck_newline::detect(modelPath));
        if (!fout_w.ok()) { console.error("Cannot write: " + outputPath); return 1; }
        std::ostream& fout = fout_w.stream();
        for (const auto& l : lines) fout << l << "\n";
        fout_w.close();
    }

    console.println("[optimize] Done -> " + outputPath);
    return 0;
}
