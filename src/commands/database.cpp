#include "database.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/DeckWriter.h"
#include "parser/IncludeClosure.h"   // 인클루드에 이미 있는 카드 · 읽지 않은 인클루드를 말한다([85])
#include "parser/DeckScan.h"      // firstEndLine — 덧붙이는 자리는 첫 *END
#include "util/YamlComment.h"
#include "kw_util.h"   // kw_negativeIgnoredNote — 음수를 버리는 칸의 말
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고

#include <string>
#include <vector>
#include <set>
#include <fstream>
#include <sstream>
#include <iostream>
#include <cstdio>
#include <cctype>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/database]]

using KooRemapper::ConsoleOutput;

// ---------------------------------------------------------------------------
// Database keyword definitions
// ---------------------------------------------------------------------------

namespace {

struct DbKeywordDef {
    const char* name;
    const char* keyword;
    const char* comment;
    const char* role;
    bool isBinary;
};

// ASCII databases (Card 1: dt, binary, lcur, ioopt)
const DbKeywordDef DB_ASCII[] = {
    {"glstat",  "*DATABASE_GLSTAT",  "$#      dt    binary      lcur     ioopt",
     "Global statistics (energies, timestep, velocities)", false},
    {"matsum",  "*DATABASE_MATSUM",  "$#      dt    binary      lcur     ioopt",
     "Material energies per part", false},
    {"nodout",  "*DATABASE_NODOUT",  "$#      dt    binary      lcur     ioopt",
     "Nodal point output (disp/vel/acc at history nodes)", false},
    {"elout",   "*DATABASE_ELOUT",   "$#      dt    binary      lcur     ioopt",
     "Element output (stress/strain at history elements)", false},
    {"rcforc",  "*DATABASE_RCFORC",  "$#      dt    binary      lcur     ioopt",
     "Resultant contact interface forces", false},
    {"sleout",  "*DATABASE_SLEOUT",  "$#      dt    binary      lcur     ioopt",
     "Sliding interface energy", false},
    {"spcforc", "*DATABASE_SPCFORC", "$#      dt    binary      lcur     ioopt",
     "SPC reaction forces", false},
    {"nodfor",  "*DATABASE_NODFOR",  "$#      dt    binary      lcur     ioopt",
     "Nodal force groups", false},
    {"rwforc",  "*DATABASE_RWFORC",  "$#      dt    binary      lcur     ioopt",
     "Rigid wall forces", false},
    {"secforc", "*DATABASE_SECFORC", "$#      dt    binary      lcur     ioopt",
     "Cross-section forces", false},
    {"jntforc", "*DATABASE_JNTFORC", "$#      dt    binary      lcur     ioopt",
     "Joint forces", false},
    {"bndout",  "*DATABASE_BNDOUT",  "$#      dt    binary      lcur     ioopt",
     "Boundary condition output", false},
    {"abstat",  "*DATABASE_ABSTAT",  "$#      dt    binary      lcur     ioopt",
     "Airbag statistics", false},
    {"swforc",  "*DATABASE_SWFORC",  "$#      dt    binary      lcur     ioopt",
     "Spot weld/rivet forces", false},
    {"ssstat",  "*DATABASE_SSSTAT",  "$#      dt    binary      lcur     ioopt",
     "Subsystem statistics", false},
    {"deforc",  "*DATABASE_DEFORC",  "$#      dt    binary      lcur     ioopt",
     "Discrete element forces", false},
    {"disbout", "*DATABASE_DISBOUT", "$#      dt    binary      lcur     ioopt",
     "Displacement output (binary)", false},
    {"ncforc",  "*DATABASE_NCFORC",  "$#      dt    binary      lcur     ioopt",
     "Nodal contact forces", false},
    {"tprint",  "*DATABASE_TPRINT",  "$#      dt    binary      lcur     ioopt",
     "Thermal print interval", false},
    {"massout", "*DATABASE_MASSOUT", "$#      dt    binary      lcur     ioopt",
     "Added mass output", false},
};
const int DB_ASCII_COUNT = (int)(sizeof(DB_ASCII) / sizeof(DB_ASCII[0]));

// Binary databases (Card 1: dt, lcdt, beam, npltc, psetid) — d3dump · runrsf · d3drlf 의 첫 칸은 횟수(cycl)다(database.h)
const DbKeywordDef DB_BINARY[] = {
    {"d3plot",  "*DATABASE_BINARY_D3PLOT",
     "$#      dt      lcdt      beam     npltc    psetid",
     "d3plot output (full state)", true},
    {"d3thdt",  "*DATABASE_BINARY_D3THDT",
     "$#      dt      lcdt      beam     npltc    psetid",
     "d3thdt time history output", true},
    {"d3dump",  "*DATABASE_BINARY_D3DUMP",
     "$#    cycl      lcdt      beam     npltc    psetid",
     "Restart dump files", true},
    {"runrsf",  "*DATABASE_BINARY_RUNRSF",
     "$#    cycl      lcdt      beam     npltc    psetid",
     "Running restart files", true},
    {"intfor",  "*DATABASE_BINARY_INTFOR",
     "$#      dt      lcdt      beam     npltc    psetid",
     "Interface force file", true},
    {"d3drlf",  "*DATABASE_BINARY_D3DRLF",
     "$#    cycl      lcdt      beam     npltc    psetid",
     "Dynamic relaxation output", true},
};
const int DB_BINARY_COUNT = (int)(sizeof(DB_BINARY) / sizeof(DB_BINARY[0]));

struct DbPreset {
    const char* name;
    const char* description;
    std::vector<std::string> ascii;
    std::vector<std::string> binary;
    bool extentBinary;
};

std::vector<DbPreset> db_getPresets() {
    std::vector<DbPreset> presets;
    presets.push_back({"all", "Maximum output for comprehensive analysis",
        {"glstat","matsum","nodout","elout","rcforc","sleout","spcforc","nodfor",
         "rwforc","secforc","jntforc","bndout","abstat","swforc","ssstat","deforc",
         "disbout","ncforc","tprint","massout"},
        {"d3plot","d3thdt","d3dump","runrsf"}, true});
    presets.push_back({"drop", "Drop test analysis",
        {"glstat","matsum","nodout","elout","rcforc","sleout","spcforc","rwforc",
         "nodfor","secforc","bndout","ncforc"},
        {"d3plot","d3thdt","d3dump"}, true});
    presets.push_back({"crash", "Crash / impact analysis",
        {"glstat","matsum","nodout","elout","rcforc","sleout","spcforc","rwforc",
         "nodfor","secforc","swforc","ncforc","abstat"},
        {"d3plot","d3thdt","d3dump"}, true});
    presets.push_back({"static", "Static / implicit analysis",
        {"glstat","matsum","nodout","elout","spcforc","nodfor","bndout","secforc"},
        {"d3plot","d3thdt"}, true});
    presets.push_back({"thermal", "Thermal analysis",
        {"glstat","matsum","nodout","elout","spcforc","tprint","bndout"},
        {"d3plot","d3thdt"}, true});
    presets.push_back({"forming", "Metal forming analysis",
        {"glstat","matsum","nodout","elout","rcforc","sleout","spcforc","nodfor",
         "secforc","ncforc","swforc"},
        {"d3plot","d3thdt","d3dump"}, true});
    presets.push_back({"modal", "Modal / eigenvalue analysis",
        {"glstat","matsum","nodout","elout","spcforc"},
        {"d3plot"}, false});
    presets.push_back({"minimal", "Minimal essential output",
        {"glstat","matsum"}, {"d3plot"}, false});
    return presets;
}

std::string db_buildExtentBinary(int neiph, int neips, int maxint,
                                  int strflg, int sigflg, int epsflg,
                                  int rltflg, int engflg, int cmpflg) {
    std::stringstream ss;
    ss << "*DATABASE_EXTENT_BINARY\n";
    ss << "$#   neiph     neips    maxint    strflg    sigflg    epsflg    rltflg    engflg\n";
    char buf[256];
    snprintf(buf, sizeof(buf), "%10d%10d%10d%10d%10d%10d%10d%10d\n",
             neiph, neips, maxint, strflg, sigflg, epsflg, rltflg, engflg);
    ss << buf;
    ss << "$#  cmpflg    ieverp    beamip     dcomp      shge     stssz    n3thdt   ialemat\n";
    snprintf(buf, sizeof(buf), "%10d%10d%10d%10d%10d%10d%10d%10d\n",
             cmpflg, 0, 0, 1, 1, 0, 0, 0);
    ss << buf;
    return ss.str();
}

} // anonymous namespace

// ---------------------------------------------------------------------------
// runDatabase
// ---------------------------------------------------------------------------

int runDatabase(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("database", tabLine));
            return 1;
        }
    }
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    std::string configDir;
    {
        size_t sp = yamlFile.find_last_of("/\\");
        if (sp != std::string::npos) configDir = yamlFile.substr(0, sp);
    }

    std::string modelPath, outputPath;
    std::string preset;
    double dt = 0.001;
    double dt_plot = 0.0;
    double dt_thdt = 0.0;
    double dt_dump = 0.0;

    std::set<std::string> enabledAscii;
    std::set<std::string> enabledBinary;
    bool extentBinary = false;
    bool hasIndividual = false;

    int neiph = 0, neips = 0, maxint = 3;
    int strflg = 1, sigflg = 1, epsflg = 1, rltflg = 1, engflg = 1, cmpflg = 0;

    std::string line;
    enum class Section { NONE, ASCII, BINARY, EXTENT };
    Section section = Section::NONE;
    // D12(2026-12-03) — 맨 위 키 · extent 칸 · ascii/binary 의 카드 이름(표 DB_ASCII · DB_BINARY). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard topG("database", {"model", "output", "preset", "dt", "dt_plot", "dt_thdt", "dt_dump", "ascii",
                                                "binary", "extent"});
    KooRemapper::YamlKeyGuard extentG("database", {"neiph", "neips", "maxint", "strflg", "sigflg", "epsflg", "rltflg", "engflg",
                                                   "cmpflg"});
    KooRemapper::YamlKeyGuard asciiG("database", {});
    for (int i = 0; i < DB_ASCII_COUNT; ++i) asciiG.known.emplace_back(DB_ASCII[i].name);
    KooRemapper::YamlKeyGuard binaryG("database", {});
    for (int i = 0; i < DB_BINARY_COUNT; ++i) binaryG.known.emplace_back(DB_BINARY[i].name);

    while (std::getline(f, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::string trimmed = line;
        size_t s = trimmed.find_first_not_of(" \t");
        if (s == std::string::npos) continue;
        trimmed = trimmed.substr(s);
        if (trimmed.empty() || trimmed[0] == '#') continue;

        int indent = (int)s;

        if (indent == 0) {
            if (trimmed.find("ascii:") == 0) { section = Section::ASCII; continue; }
            if (trimmed.find("binary:") == 0) { section = Section::BINARY; continue; }
            if (trimmed.find("extent:") == 0) { section = Section::EXTENT; continue; }
            section = Section::NONE;
        }

        size_t cp = trimmed.find(':');
        if (cp == std::string::npos) continue;
        std::string key = trimmed.substr(0, cp);
        std::string val = KooRemapper::yamlStripComment(trimmed.substr(cp + 1));
        // 따옴표 값은 공통 규칙으로 푼다(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 — 2026-12-03 전엔 앞뒤 따옴표 글자만
        //   깎아 pyKooCAE 가 쓴 "\uD55C…" 경로를 그 글자 그대로 찾았다). 따옴표 아닌 값은 예전처럼 앞뒤 공백 · 따옴표 글자를 깎는다
        const std::string quoted = KooRemapper::yamlTrimEdges(val);
        if (KooRemapper::yamlIsQuotedScalar(quoted)) {
            val = KooRemapper::yamlDecodeQuotedScalar(quoted);
        } else {
            size_t vs = val.find_first_not_of(" \t\"'");
            size_t ve = val.find_last_not_of(" \t\"'");
            if (vs != std::string::npos) val = val.substr(vs, ve - vs + 1);
            else val = "";
        }

        // D12 — 구역마다 그 표로 본다
        if (section == Section::NONE) { if (auto m = topG.check(key); !m.empty()) console.warning(m); }
        else if (section == Section::ASCII) { if (auto m = asciiG.check(key, "ascii 아래"); !m.empty()) console.warning(m); }
        else if (section == Section::BINARY) { if (auto m = binaryG.check(key, "binary 아래"); !m.empty()) console.warning(m); }
        else if (auto m = extentG.check(key, "extent 아래"); !m.empty()) console.warning(m);

        if (section == Section::NONE) {
            if (key == "model") {
                // YAML 폴더 기준(절대 경로는 그대로) — 예전엔 폴더 붙은 상대 경로만 작업 폴더에서 찾았다
                modelPath = KooRemapper::yamlResolvePath(configDir, val);
            } else if (key == "output") {
                outputPath = KooRemapper::yamlResolvePath(configDir, val);
            } else if (key == "preset") preset = val;
            // 수 칸 — 값 전체가 수(사용자 결정 Q3 · U4 · 예전엔 try { std::stod } catch(...) {} 가 「1,5」 를 1 로 · 못 읽으면 기본값으로)
            else if (key == "dt")      dt = KooRemapper::yamlReal("dt", val);
            else if (key == "dt_plot") dt_plot = KooRemapper::yamlReal("dt_plot", val);
            else if (key == "dt_thdt") dt_thdt = KooRemapper::yamlReal("dt_thdt", val);
            else if (key == "dt_dump") dt_dump = KooRemapper::yamlReal("dt_dump", val);
        } else if (section == Section::ASCII) {
            hasIndividual = true;
            if (KooRemapper::yamlBool(key, val, false)) enabledAscii.insert(key);
        } else if (section == Section::BINARY) {
            hasIndividual = true;
            if (KooRemapper::yamlBool(key, val, false)) enabledBinary.insert(key);
        } else if (section == Section::EXTENT) {
            extentBinary = true;
            // 수 칸은 값 전체가 정수일 때만 받는다(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔 둘레의 말없는
            //   catch(...) 가 못 읽은 값을 버리고 std::stoi 가 앞머리 수만 읽었다(「1,5」 → 1 · rc 0)
            if      (key == "neiph")  neiph  = KooRemapper::yamlInt("neiph", val);
            else if (key == "neips")  neips  = KooRemapper::yamlInt("neips", val);
            else if (key == "maxint") maxint = KooRemapper::yamlInt("maxint", val);
            else if (key == "strflg") strflg = KooRemapper::yamlInt("strflg", val);
            else if (key == "sigflg") sigflg = KooRemapper::yamlInt("sigflg", val);
            else if (key == "epsflg") epsflg = KooRemapper::yamlInt("epsflg", val);
            else if (key == "rltflg") rltflg = KooRemapper::yamlInt("rltflg", val);
            else if (key == "engflg") engflg = KooRemapper::yamlInt("engflg", val);
            else if (key == "cmpflg") cmpflg = KooRemapper::yamlInt("cmpflg", val);
        }
    }
    f.close();

    if (modelPath.empty() || outputPath.empty()) {
        console.error("model and output are required");
        return 1;
    }
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드와 같은 파일이면 열기 전에 거절한다
    if (KooRemapper::output_guard::refuse("database", {outputPath}, KooRemapper::output_guard::configAndModel(yamlFile, modelPath), console)) return 1;

    if (!hasIndividual && !preset.empty()) {
        auto presets = db_getPresets();
        bool found = false;
        for (const auto& p : presets) {
            if (preset == p.name) {
                for (const auto& a : p.ascii) enabledAscii.insert(a);
                for (const auto& b : p.binary) enabledBinary.insert(b);
                if (p.extentBinary) extentBinary = true;
                found = true;
                console.info("Preset: " + std::string(p.name) + " (" + p.description + ")");
                break;
            }
        }
        if (!found) {
            console.error("Unknown preset: " + preset);
            console.info("Available: all, drop, crash, static, thermal, forming, modal, minimal");
            return 1;
        }
    } else if (!hasIndividual && preset.empty()) {
        preset = "all";
        auto presets = db_getPresets();
        for (const auto& p : presets) {
            if (preset == p.name) {
                for (const auto& a : p.ascii) enabledAscii.insert(a);
                for (const auto& b : p.binary) enabledBinary.insert(b);
                if (p.extentBinary) extentBinary = true;
                console.info("Preset: all (default — maximum output)");
                break;
            }
        }
    }

    // 음수 간격 — 뜻이 없다(Vol_I *DATABASE_OPTION 의 DT 는 0 이 「내지 않음」). 예전엔 dt: -1 을 카드에 그대로 적고 나머지는 말없이 버렸다(2026-12-26)
    {
        std::string neg;
        kw_addNegative(neg, "dt", dt);
        kw_addNegative(neg, "dt_plot", dt_plot);
        kw_addNegative(neg, "dt_thdt", dt_thdt);
        kw_addNegative(neg, "dt_dump", dt_dump);
        if (!neg.empty()) console.warning(kw_negativeIgnoredNote("database", neg, "기본값을 쓴다(dt 0.001 · dt_plot 은 dt 의 10 배 · dt_thdt 는 dt · dt_dump 는 dt_plot 의 10 배)"));
        if (dt < 0) dt = 0.001;
    }
    if (dt_plot <= 0) dt_plot = dt * 10.0;
    if (dt_thdt <= 0) dt_thdt = dt;
    if (dt_dump <= 0) dt_dump = dt_plot * 10.0;

    console.info("Reading model: " + modelPath);
    std::ifstream modelFile(modelPath);
    if (!modelFile.is_open()) { console.error("Cannot open model: " + modelPath); return 1; }
    KooRemapper::yamlSkipBOM(modelFile);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다

    std::vector<std::string> rawLines;
    {
        std::string ln;
        while (std::getline(modelFile, ln)) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            rawLines.push_back(ln);
        }
    }
    modelFile.close();
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelPath); !w.empty()) console.warning(w);

    std::set<std::string> existingKeywords;
    auto scanLine = [&existingKeywords](const std::string& ln) {
        if (!KooRemapper::deckscan::isKeywordLine(ln)) return true;   // 1열 규칙 — 들여 쓴 「  *DATABASE_…」 글(*COMMENT · 제목)은 있는 카드가 아니다
        const std::string kw = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(ln));
        if (kw.rfind("*DATABASE_", 0) == 0) existingKeywords.insert(kw);
        return kw != "*END";
    };
    for (const auto& ln : rawLines) scanLine(ln);
    // 인클루드에 든 카드도 이미 있는 카드다(2026-12-26 — 예전엔 주 덱만 보아 같은 카드를 한 벌 더 넣었다). 줄은 흘려 읽는다 · 그 파일의 *END 까지
    for (const auto& inc : KooRemapper::include_closure::readPaths(modelPath).files) {
        std::ifstream in(inc.path);
        KooRemapper::yamlSkipBOM(in);
        for (std::string ln; std::getline(in, ln) && scanLine(ln);) {}
    }

    if (!existingKeywords.empty()) {
        console.info("Existing DATABASE keywords found: " + std::to_string(existingKeywords.size()));
        for (const auto& kw : existingKeywords) console.println("  " + kw);
    }

    std::string insertBlock;
    int insertedCount = 0;
    int skippedCount = 0;

    insertBlock += "$\n";
    insertBlock += "$ === DATABASE OUTPUT CONTROL (auto-generated by KooRemapper) ===\n";
    insertBlock += "$\n";

    char buf[256];
    for (int i = 0; i < DB_ASCII_COUNT; ++i) {
        const auto& def = DB_ASCII[i];
        if (enabledAscii.find(def.name) == enabledAscii.end()) continue;
        std::string kwUp = def.keyword;
        for (auto& c : kwUp) c = (char)toupper((unsigned char)c);
        if (existingKeywords.count(kwUp)) {
            console.println("  [SKIP] " + std::string(def.keyword) + " (already exists)");
            skippedCount++;
            continue;
        }
        insertBlock += std::string(def.keyword) + "\n";
        insertBlock += std::string(def.comment) + "\n";
        snprintf(buf, sizeof(buf), "%10.4g%10d%10d%10d\n", dt, 0, 0, 1);
        insertBlock += buf;
        insertedCount++;
    }

    std::map<std::string, double> written;   // 적은 binary 카드 → 첫 칸의 값
    for (int i = 0; i < DB_BINARY_COUNT; ++i) {
        const auto& def = DB_BINARY[i];
        if (enabledBinary.find(def.name) == enabledBinary.end()) continue;
        std::string kwUp = def.keyword;
        for (auto& c : kwUp) c = (char)toupper((unsigned char)c);
        if (existingKeywords.count(kwUp)) {
            console.println("  [SKIP] " + std::string(def.keyword) + " (already exists)");
            skippedCount++;
            continue;
        }
        double interval = dt;
        if (std::string(def.name) == "d3plot") interval = dt_plot;
        else if (std::string(def.name) == "d3thdt") interval = dt_thdt;
        else if (std::string(def.name) == "d3dump") interval = dt_dump;
        else if (std::string(def.name) == "runrsf") interval = dt_dump;
        else if (std::string(def.name) == "d3drlf") interval = dt_plot;
        insertBlock += std::string(def.keyword) + "\n";
        insertBlock += std::string(def.comment) + "\n";
        written[def.name] = interval;
        snprintf(buf, sizeof(buf), "%s%10d%10d%10d%10d\n", db_binaryFirstField(def.name, interval).c_str(), 0, 0, 0, 0);
        insertBlock += buf;
        insertedCount++;
    }
    if (const std::string w = db_countWarning(written); !w.empty()) console.warning(w);

    if (extentBinary) {
        if (existingKeywords.count("*DATABASE_EXTENT_BINARY")) {
            console.println("  [SKIP] *DATABASE_EXTENT_BINARY (already exists)");
            skippedCount++;
        } else {
            insertBlock += db_buildExtentBinary(neiph, neips, maxint,
                                                 strflg, sigflg, epsflg,
                                                 rltflg, engflg, cmpflg);
            insertedCount++;
        }
    }

    // 맨 *INCLUDE 의 카드는 위에서 이미 있는 카드로 셌다 — 남는 것은 따라가지 못한 인클루드(못 찾은 파일 · *INCLUDE_TRANSFORM)뿐이다
    if (const std::string w = KooRemapper::include_closure::unreadWarning(modelPath, "같은 카드가 그 안에 있으면 두 장이 된다"); !w.empty()) console.warning(w);

    insertBlock += "$\n";
    insertBlock += "$ === END DATABASE OUTPUT CONTROL ===\n";
    insertBlock += "$\n";

    console.info("Writing output: " + outputPath);
    KooRemapper::DeckWriter out_w(outputPath, KooRemapper::deck_newline::detect(modelPath));
    if (!out_w.ok()) { console.error("Cannot write: " + outputPath); return 1; }
    std::ostream& out = out_w.stream();

    // ★블록은 주 덱의 **첫** *END 앞에 한 번 — LS-DYNA 는 첫 *END 에서 멈춘다. 예전엔 *END 마다 넣어 *END 가 둘인 덱에 같은
    //   *DATABASE_* 카드가 두 벌 나갔다(셋째 묶음)
    // LONG(20 칸) 덱이면 새 카드도 20 칸으로 — 예전엔 10 칸 *DATABASE_* 카드가 rc 0 으로 섞였다(2026-11-22)
    if (KooRemapper::deckFieldWidth(rawLines) >= 20) {
        std::vector<std::string> bl;
        std::istringstream bs(insertBlock);
        for (std::string x; std::getline(bs, x);) bl.push_back(x);
        KooRemapper::widenGeneratedCards(bl, 20);
        insertBlock.clear();
        for (const auto& x : bl) insertBlock += x + "\n";
    }
    const size_t endAt = KooRemapper::deckscan::firstEndLine(rawLines);
    const bool endFound = endAt < rawLines.size();
    for (size_t i = 0; i < rawLines.size(); ++i) {
        if (i == endAt) out << insertBlock;
        out << rawLines[i] << "\n";
    }

    if (!endFound) {
        out << insertBlock;
        out << "*END\n";
    }
    out_w.close();

    std::cout << "\n";
    console.success("Inserted: " + std::to_string(insertedCount) + " keyword(s)");
    if (skippedCount > 0) console.info("Skipped: " + std::to_string(skippedCount) + " (already exist)");

    return 0;
}
