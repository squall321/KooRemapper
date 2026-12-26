#include "strip.h"
#include "parser/IncludeClosure.h"   // FlatDeck — flatten_includes(2026-10-17)
#include "parser/IncludeScan.h"      // 덱이 쪼개져 있나 — 안내·거절
#include "parser/OutputGuard.h"      // 쓸 파일이 읽는 파일을 덮나 — 공용 관문
#include "parser/DeckWriter.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "assembly/ModelAssembler.h"   // forEachElementCard — 요소 카드 걸음 정본
#include "parser/DeckScan.h"
#include "parser/ElemRefScan.h"      // 지운 요소를 가리키는 카드

#include <string>
#include <vector>
#include <set>
#include <fstream>
#include <algorithm>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/strip]]

using KooRemapper::ConsoleOutput;

// ─────────────────────────────────────────────────────────────
// Minimal YAML helpers
// ─────────────────────────────────────────────────────────────

static std::string st_trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
static std::string st_stripQuotes(const std::string& s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}

static std::string st_toUpper(const std::string& s) {
    std::string r = s;
    for (auto& c : r) c = (char)toupper((unsigned char)c);
    return r;
}

// ─────────────────────────────────────────────────────────────
// runStrip
// ─────────────────────────────────────────────────────────────

int runStrip(const std::string& yamlFile, ConsoleOutput& console)
{
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("strip", tabLine));
            return 1;
        }
    }
    // --- Parse YAML config ---
    KooRemapper::YamlIn yf(yamlFile, {}, {"keywords"});   // 논리 줄 — 여러 줄 값과 여러 줄 목록을 한 줄로 읽는다
    if (!yf.is_open()) {
        console.error(yf.error().empty() ? "Cannot open config: " + yamlFile : yf.error());
        return 1;
    }
    KooRemapper::yamlSkipBOM(yf);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    std::string modelPath, outputPath;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    std::vector<std::string> stripKeywords;
    bool inKeywordsList = false;
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard keyGuard("strip", {"flatten_includes", "model", "input", "output", "keywords"});

    std::string yline;
    while (std::getline(yf, yline)) {
        std::string trimmed = st_trim(yline);
        if (trimmed.empty() || trimmed[0] == '#') continue;

        // Count indent for list detection
        int indent = 0;
        while (indent < (int)yline.size() && yline[indent] == ' ') ++indent;

        // List item under keywords:
        if (inKeywordsList && trimmed.size() > 2 && trimmed[0] == '-') {
            if (indent <= 0) { inKeywordsList = false; }
            else {
                std::string val = st_trim(KooRemapper::yamlStripComment(trimmed.substr(1)));
                val = st_stripQuotes(val);
                if (!val.empty()) stripKeywords.push_back(val);
                continue;
            }
        }

        // Top-level key: value
        size_t colon = trimmed.find(':');
        if (colon == std::string::npos) continue;

        std::string key = st_trim(trimmed.substr(0, colon));
        std::string val = st_trim(KooRemapper::yamlStripComment(trimmed.substr(colon + 1)));
        val = st_stripQuotes(val);

        if (key == "flatten_includes") {
            bool ok = true;
            flattenIncludes = KooRemapper::yamlBoolValue(val, ok);
            if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
        } else if (key == "model" || key == "input") {
            modelPath = val;
        } else if (key == "output") {
            outputPath = val;
        } else if (key == "keywords") {
            inKeywordsList = true;
            // Inline list: keywords: ["*NODE", "*ELEMENT_SOLID"]
            if (!val.empty() && val[0] == '[') {
                // Parse inline array
                std::string inner = val.substr(1);
                size_t rb = inner.rfind(']');
                if (rb != std::string::npos) inner = inner.substr(0, rb);
                // 칸은 따옴표 밖 쉼표에서만 가른다(공통 규칙 · util/YamlComment.h — 예전엔 쉼표마다 갈랐다 · 2026-12-03)
                for (const std::string& tok : KooRemapper::yamlFlowListItems(inner))
                    if (!tok.empty()) stripKeywords.push_back(tok);
                inKeywordsList = false;
            }
        } else {
            inKeywordsList = false;
            if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
        }
    }
    yf.close();

    // Resolve paths relative to config dir
    std::string configDir;
    {
        size_t sep = yamlFile.find_last_of("/\\");
        if (sep != std::string::npos)
            configDir = yamlFile.substr(0, sep);
    }
    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    modelPath = resolvePath(modelPath);
    outputPath = resolvePath(outputPath);

    // Validate
    if (modelPath.empty()) {
        console.error("'model' (or 'input') is required in YAML config");
        return 1;
    }
    if (outputPath.empty()) {
        // Default: input_stripped.k
        size_t dot = modelPath.rfind('.');
        if (dot != std::string::npos)
            outputPath = modelPath.substr(0, dot) + "_stripped" + modelPath.substr(dot);
        else
            outputPath = modelPath + "_stripped";
    }
    // ★펼치기만(2026-12-19 · 사용자 결정 PY B (나) 「strip 이 flatten_includes: true 일 때 keywords 를 비워도 된다(펼치기만)」) — keywords 가 비고
    //   flatten_includes 가 참이면 닫힘을 펼친 한 덱을 거르지 않고 그대로 쓴다(플랫폼이 인클루드 덱을 파생할 때 부른다). flatten_includes 가 없으면
    //   지금처럼 rc 1
    const bool flattenOnly = stripKeywords.empty() && flattenIncludes;
    if (stripKeywords.empty() && !flattenIncludes) {
        console.error("'keywords' list is required (nothing to strip)");
        return 1;
    }
    // ★산출이 읽는 파일과 같으면 거절한다 — 거르기는 산출을 열어(잘라 비워) 놓고 주 덱을 흘려 읽는다. 같은 파일이면 입력이 0 바이트가
    //   되고 rc 0(「Total lines: 0」)이었다(2026-11-07 검토 #6). 읽는 파일은 extract-parts · cleanup-nodes 와 같다 — 설정 YAML · 주 덱 ·
    //   인클루드 닫힘 · 이름이 가리킨 경로(깊이 상한을 넘은 것) · 따라가지 않는 변형 인클루드(`*INCLUDE_TRANSFORM` …)의 파일(산출 덱이 그
    //   카드를 그대로 실어 덮으면 산출이 가리키는 파일이 사라진다). 예전엔 주 덱 · 인클루드만 견주어 설정 · 변형 인클루드의 파일을 덮고
    //   rc 0 이었다(셋째 묶음). 거절은 공용 관문(`output_guard`)이 말한다
    if (KooRemapper::output_guard::refuse("strip", {outputPath},
                                          KooRemapper::output_guard::configAndModel(yamlFile, modelPath), console))
        return 1;

    // Build uppercase match set for keywords
    // Each entry is matched as a PREFIX of the line's keyword.
    // e.g. "*NODE" matches "*NODE", "*NODE_TITLE", etc.
    // e.g. "*ELEMENT" matches "*ELEMENT_SOLID", "*ELEMENT_SHELL", etc.
    std::set<std::string> stripSet;
    for (auto& kw : stripKeywords) {
        std::string up = st_toUpper(kw);
        // Ensure leading *
        if (!up.empty() && up[0] != '*') up = "*" + up;
        stripSet.insert(up);
    }

    if (flattenOnly) console.info("Flatten only (keywords 없음 — 거르지 않는다): " + modelPath);
    else console.info("Strip keywords from: " + modelPath);
    for (auto& kw : stripKeywords)
        console.info("  strip: " + kw);

    // ★인클루드(2026-10-17) — strip 은 주 덱 줄만 거른다. 인클루드 안의 카드는 걸러지지 않고 *INCLUDE 줄로 남거나(그 줄을
    //   지우면) 통째로 사라진다 — 어느 쪽이든 「이 키워드를 뺀 덱」이 아니다. 펼치지 않으면 멈춘다.
    // ★`flatten_includes`(2026-10-17) — 인클루드 닫힘을 펼친 덱(주 덱 옆 임시 파일)을 읽고 고친다 · 산출은 홀로 선다
    const std::string modelOrig = modelPath;
    KooRemapper::include_closure::FlatDeck flat;
    if (flattenIncludes) {
        std::string why;
        if (!flat.make(modelPath, why)) { console.error("flatten_includes: " + why); return 1; }
        if (flat.active()) {
            console.info("flatten_includes: 인클루드 " + std::to_string(flat.files()) +
                         "개를 펼쳐 한 덱으로 고친다 — 산출은 홀로 선다");
            modelPath = flat.path();
        } else if (flattenOnly) {
            console.info("flatten_includes: 인클루드가 없다 — 덱을 그대로 쓴다");
        }
    }
    if (!flat.active() && KooRemapper::include_scan::scanFile(modelPath).count > 0) {
        // 지울 키워드가 인클루드 안에도 있을 때만 멈춘다 — 그 밖의 인클루드 카드는 *INCLUDE 줄과 함께 그대로 남는 것이 맞다
        std::vector<std::string> mainLines;
        {
            std::ifstream mf(modelPath);
            for (std::string l; std::getline(mf, l);) { if (!l.empty() && l.back() == '\r') l.pop_back(); mainLines.push_back(l); }
        }
        const auto clo = KooRemapper::include_closure::read(modelPath, mainLines);
        if (!stripSet.count("*INCLUDE"))   // *INCLUDE 를 지우라고 했으면 그 카드째 사라진다
            if (const std::string w = KooRemapper::include_closure::unreadWarning(modelPath, "지울 키워드가 그 안에 있으면 그대로 남는다"); !w.empty()) console.warning(w);
        for (const auto& fl : clo.files)
            for (const auto& l : fl.lines) {
                if (l.empty() || l[0] != '*') continue;
                const std::string up = st_toUpper(l.substr(0, l.find_first_of(" \t")));
                for (const auto& want : stripSet) {
                    if (up.rfind(want, 0) != 0) continue;
                    console.error("지울 키워드 " + want + " 가 인클루드 「" + fl.path + "」 안에도 있다 — 주 덱만 거르면 그 카드가 "
                                  "그대로 남는다. `flatten_includes: true` 를 주면 닫힘을 펼쳐 한 덱에서 지운다");
                    return 1;
                }
            }
    }

    // --- Read input file ---
    std::ifstream inf(modelPath);
    if (!inf.is_open()) {
        console.error("Cannot open input: " + modelPath);
        return 1;
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelPath); !w.empty()) console.warning(w);
    KooRemapper::yamlSkipBOM(inf);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다

    KooRemapper::DeckWriter outf_w(outputPath, KooRemapper::deck_newline::detect(modelOrig));
    if (!outf_w.ok()) {
        console.error("Cannot open output: " + outputPath);
        return 1;
    }
    std::ostream& outf = outf_w.stream();

    auto shouldStrip = [&](const std::string& keywordLine) {
        const std::string upper = st_toUpper(st_trim(keywordLine));
        for (const auto& sk : stripSet) {
            // Check if any strip keyword is a prefix of this keyword line, and a complete keyword match:
            // either exact length, or next char is space/underscore/tab
            if (upper.size() >= sk.size() && upper.compare(0, sk.size(), sk) == 0 &&
                (upper.size() == sk.size() || upper[sk.size()] == ' ' || upper[sk.size()] == '_' || upper[sk.size()] == '\t')) return true;
        }
        return false;
    };

    // Line-by-line processing
    bool skipping = false;
    bool cutElements = false, keptRefs = false;   // *ELEMENT 를 지웠나 · 요소를 가리킬 수 있는 카드를 남겼나
    long long totalLines = 0;
    long long skippedLines = 0;
    std::string line;

    while (std::getline(inf, line)) {
        ++totalLines;

        // Check if this line starts a new keyword block
        if (!line.empty() && line[0] == '*') {
            const std::string kw = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(line));
            if (shouldStrip(line)) {
                skipping = true;
                cutElements = cutElements || kw.rfind("*ELEMENT", 0) == 0;
                ++skippedLines;
                continue;
            } else {
                skipping = false;
                keptRefs = keptRefs || kw == "*INCLUDE" || KooRemapper::idrefs::mayReference(kw);
            }
        }

        if (skipping) {
            ++skippedLines;
            continue;
        }

        outf << line << "\n";
    }

    inf.close();
    outf_w.close();

    console.info("Output: " + outputPath);
    console.info("  Total lines: " + std::to_string(totalLines));
    console.info("  Stripped:     " + std::to_string(skippedLines));
    console.info("  Remaining:    " + std::to_string(totalLines - skippedLines));

    // ★지운 요소를 가리키는 카드(초기 응력 · 세트 · 이력 …)가 남았으면 말한다(2026-12-26 — assemble 의 strip 과 같은 글 · 예전엔 말이 없었다). 그런 카드가 있을
    //   수 있을 때만 요소 블록을 다시 읽는다
    if (cutElements && keptRefs) {
        std::ifstream again(modelPath);
        std::vector<std::string> cut;
        bool on = false;
        for (std::string l; std::getline(again, l);) {
            if (!l.empty() && l.back() == '\r') l.pop_back();
            if (!l.empty() && l[0] == '*') {
                const std::string kw = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(l));
                on = KooRemapper::isKeywordCardName(kw) || (kw.rfind("*ELEMENT", 0) == 0 && shouldStrip(l));
            }
            if (on) cut.push_back(l);
        }
        std::map<KooRemapper::idrefs::ElemFamily, std::set<int>> gone;
        size_t n = 0;
        KooRemapper::forEachElementCard(cut, [&](const KooRemapper::ElementCardView& c) {
            using F = KooRemapper::ElemFamily;
            using G = KooRemapper::idrefs::ElemFamily;
            if (c.eid > 0 && gone[c.family == F::SHELL ? G::Shell : c.family == F::TSHELL ? G::TShell : G::Solid].insert(c.eid).second) ++n;
        });
        std::vector<KooRemapper::elemrefs::Report> left;
        for (const auto& [fam, eids] : gone) left.push_back(KooRemapper::elemrefs::scanDeck(outputPath, eids, fam));
        if (const std::string w = KooRemapper::elemrefs::leftAfterStrip(left, n); !w.empty()) console.warning(w);
    }

    return 0;
}
