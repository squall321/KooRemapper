#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙(들여 쓴 `*` 줄은 데이터 · 3차 7판)
#include "standalone_ops.h"
#include "parser/DeckWriter.h"   // 쓰기 실패를 공용 기록에(3차 4판 L-18)
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "assembly/ModelAssembler.h"
#include "assembly/AssemblyConfig.h"
#include "assembly/AssemblyConfigReader.h"
#include "cli/ConsoleOutput.h"
#include "commands/rebind.h"
#include "commands/pid_block.h"   // target_pid · target_pids 읽기
#include "parser/FragmentMap.h"
#include "parser/IncludeClosure.h"   // 이월 적용 — 산출 · 보고가 인클루드 파일을 덮지 않게(clobberPair)
#include "parser/OutputGuard.h"
#include "util/Sha256.h"
#include "util/StagedWrite.h"   // 이월 적용 — 임시 파일 + 바꿔 넣기(extract-parts 와 같은 도우미)
#include "util/StrictJson.h"
#include <filesystem>
#include <fstream>
#include <functional>
#include <memory>
#include <sstream>
#include <string>
#include <vector>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]

using namespace KooRemapper;

// ══════════════════════════════════════════════════════════════════════════════
// Standalone commands for operations that were previously assemble-only
// ══════════════════════════════════════════════════════════════════════════════

// Helper: common YAML parsing setup
struct StandaloneYamlBase {
    std::string modelFile, outputFile, configDir;
    double matE = 0.0, matNu = std::nan("");   // 안 적은 nu 는 NaN — 0 은 적은 값이다

    static std::string trim(const std::string& s) {
        size_t a=0, b=s.size();
        while (a<b && std::isspace((unsigned char)s[a])) ++a;
        while (b>a && std::isspace((unsigned char)s[b-1])) --b;
        return s.substr(a,b-a);
    }
    static int countIndent(const std::string& s) {
        int n=0; while (n<(int)s.size() && s[n]==' ') ++n; return n;
    }
    // 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
    //   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
    static std::string stripQuotes(const std::string& s) {
        return KooRemapper::yamlDecodeQuotedScalar(s);
    }
    // 'key: value' 줄의 키 — operations 항목 첫 줄('- type: hex20')은 대시를 떼고 읽는다.
    // 예전엔 키가 '- type'·'- source_pid' 가 되어 항목의 첫 키를 조용히 버렸다(convert 가 hex20 대신 tet10 기본값).
    static std::string keyOf(const std::string& tr, size_t cp) {
        std::string k = trim(tr.substr(0, cp));
        // 대시 판정은 아래 목록 분기들과 같게 '- '(공백)만 — 예전엔 '-\t' 도 떼어 탭 항목이 앞 항목을 덮어썼다
        if (k.size() >= 2 && k[0] == '-' && k[1] == ' ') k = trim(k.substr(2));
        return k;
    }
    // 키가 목록 항목 첫 줄('- layers:')이면 키 열은 대시 다음 — 블록을 여는 키의 들여쓰기 기준이 된다.
    // 예전엔 대시 줄 들여쓰기를 기준 삼아 같은 항목의 형제 키들을 블록 안으로 삼켰다.
    static int keyIndent(const std::string& tr, int indent) {
        if (tr.substr(0,2) != "- ") return indent;
        size_t i = 1;
        while (i < tr.size() && tr[i] == ' ') ++i;
        return indent + (int)i;
    }

    bool resolveFiles(const std::string& yamlFile) {
        size_t lastSlash = yamlFile.find_last_of("/\\");
        if (lastSlash != std::string::npos) configDir = yamlFile.substr(0, lastSlash);
        // 설정 파일도 이 실행이 읽는 파일이다 — 쓰기 관문(`output_guard`)이 output 과 견준다(이름이 .yaml 이 아니어도)
        KooRemapper::output_guard::noteConfig(yamlFile);
        return true;
    }

    // 절대 경로가 아니면 YAML 이 있는 폴더 기준으로 푼다(assemble 과 같은 규칙).
    // 예전엔 '/' 가 없는 이름만 붙여, '../arc30/arc30_flat.k' 같은 상대 경로는 실행 폴더에서 찾아 열지 못했다.
    std::string resolvePath(const std::string& p) const {
        return KooRemapper::yamlResolvePath(configDir, p);
    }

    // operations 항목 수 — 단독 명령은 한 항목만 다루므로, 여러 개면 조용히 합치지 말고 거부해야 한다.
    // 반환 -1 = 항목 대시 들여쓰기가 일관되지 않아 항목 수를 셀 수 없음 — 예전엔 그런 대시를
    // 세지 않아 항목 하나로 보고 뒤 항목만 조용히 적용했다(quad8 을 버리고 tria6 만 실행).
    static int countOperations(const std::string& yamlFile) {
        KooRemapper::YamlIn f(yamlFile, KooRemapper::yamlCardBlockKeys());   // 논리 줄(카드 블록은 줄째)
        if (!f.is_open()) return 0;
        KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다
        int opsIndent = -1;   // 'operations:' 키의 들여쓰기
        int itemIndent = -1;  // 항목 대시의 들여쓰기 — 하위 목록(layers·points·targets)은 더 깊어 세지 않는다
        // 현재 열려 있는 블록 키(값이 빈 'layers:'·'targets:' 등)의 들여쓰기 스택. 하나만 기억하면
        // 목록 항목 안의 중첩 매핑('gauss:')이 닫혀도 값이 되돌아오지 않아, 그 다음 형제 항목 대시를
        // '들여쓰기가 어긋났다'며 정상 YAML 을 거부했다.
        std::vector<int> blockIndents;
        int literalIndent = -1; // '|' 블록(material_card 등) 키의 들여쓰기 — 그 안의 카드 줄은 YAML 구조가 아니다
        int count = 0;
        std::string ln;
        while (std::getline(f, ln)) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            int indent = countIndent(ln);
            std::string tr = trim(ln);
            if (literalIndent >= 0) {
                if (tr.empty() || indent > literalIndent) continue;
                literalIndent = -1;
            }
            if (tr.empty() || tr[0] == '#') continue;
            if (opsIndent < 0) {
                size_t cp = tr.find(':');
                if (cp != std::string::npos && trim(tr.substr(0, cp)) == "operations") opsIndent = indent;
                continue;
            }
            if (tr.substr(0,2) == "- " || tr == "-") {
                if (indent < opsIndent) break;   // 바깥 목록으로 나감
                if (itemIndent < 0) itemIndent = indent;
                // 대시 줄은 자기보다 깊은 블록 키를 닫는다(항목 대시 열에 맞춰 열린 키는 살아 있다)
                while (!blockIndents.empty() && blockIndents.back() > indent) blockIndents.pop_back();
                if (indent == itemIndent) {
                    ++count;
                    blockIndents.clear();
                    // '- layers:' 처럼 대시 줄이 바로 블록 키면 그 줄이 하위 목록을 연다
                    size_t dcp = tr.find(':');
                    if (dcp != std::string::npos) {
                        std::string dv = trim(KooRemapper::yamlStripComment(tr.substr(dcp+1)));
                        if (dv.empty()) blockIndents.push_back(keyIndent(tr, indent));
                        // '|-' '|+' '>2' 같은 지시자도 블록이다 — 예전엔 '|'·'>' 만 알아봐
                        // 블록 안의 '- ' 카드 줄을 항목으로 세어 '여러 op' 로 거부했다
                        else if (KooRemapper::yamlParseBlockHeader(dv).isBlock) literalIndent = keyIndent(tr, indent);
                    }
                    continue;
                }
                // 항목보다 깊은 대시는 블록 키가 열어 준 하위 목록일 때만 정상이다
                if (!blockIndents.empty() && indent >= blockIndents.back()) {
                    std::string item = trim(KooRemapper::yamlStripComment(tr));
                    if (!item.empty() && item[0] == '-' &&
                        KooRemapper::yamlParseBlockHeader(trim(item.substr(1))).isBlock) literalIndent = indent;
                    continue;
                }
                return -1;
            }
            if (indent <= opsIndent) break;      // operations 의 형제 키 — 블록 끝
            size_t cp = tr.find(':');
            if (cp != std::string::npos) {
                // 같은 열 이하의 키가 나오면 앞서 열린 블록은 닫힌 것이다
                while (!blockIndents.empty() && blockIndents.back() >= indent) blockIndents.pop_back();
                std::string v = trim(KooRemapper::yamlStripComment(tr.substr(cp+1)));
                if (v.empty()) blockIndents.push_back(keyIndent(tr, indent));   // 하위 목록/매핑을 여는 키
                else if (KooRemapper::yamlParseBlockHeader(v).isBlock) literalIndent = keyIndent(tr, indent);
            }
        }
        return count;
    }

    bool flattenIncludes = false;   // `flatten_includes: true`
    // `dynain_embed` — assemble 맨 위 키와 같은 판정(true · yes · 1 이면 켠다 · AssemblyConfigReader). 2026-12-03 — 단독 bend · formstrain 만
    //   읽던 것을 이 공통 키로 옮겨 모든 단독 op(wrap · update · restack · bend · indent · formstrain · convert · refine · elform · disconnect ·
    //   iga · warpage · offset)이 읽는다(사용자 결정 「모두 읽게」). 예전엔 아는 키(D12 표)이면서 버려 초기응력을 늘 <output>.dynain 에 따로 썼다.
    //   초기응력을 내지 않는 op 에선 쓸 것이 없다
    bool dynainEmbed = false;
    std::string flattenBad;         // 참·거짓으로 못 읽은 값(비면 없음)
    std::string dynainBad;          // dynain_embed 를 참·거짓으로 못 읽은 값(비면 없음)

    std::string getOutputPrefix() const {
        std::string op = outputFile.empty() ? modelFile : outputFile;
        op = resolvePath(op);
        if (op.size() >= 2 && op.substr(op.size()-2) == ".k")
            op = op.substr(0, op.size()-2);
        return op;
    }

    void parseCommonKey(const std::string& key, const std::string& val) {
        if      (key == "model" || key == "base_model")  modelFile = val;
        else if (key == "flatten_includes") {
            // ★인클루드 닫힘을 펼쳐 홀로 서는 한 덱으로 고친다(2026-10-17 · 사용자 결정 — 줄 때만). 로드 전에 setFlattenIncludes.
            bool ok = true;
            flattenIncludes = KooRemapper::yamlBoolValue(val, ok);
            if (!ok) flattenBad = val;
        }
        else if (key == "output") outputFile = val;
        else if (key == "dynain_embed") {
            // 참 · 거짓은 공통 규칙(yamlBoolValue — True · TRUE · on 도 참 · 2026-12-04). 못 읽으면 op 이 rc 1 로 멈춘다 — assemble 과 같다
            //   (사용자 결정 2026-12-04 「둘 다 rc 1」 · 예전엔 경고하고 거짓으로 읽어 초기 카드를 따로 썼다)
            bool ok = true;
            dynainEmbed = KooRemapper::yamlBoolValue(val, ok);
            if (!ok) dynainBad = val;
        }
        else if (key == "E")  { matE = yamlReal("E", val); }
        else if (key == "nu") { matNu = yamlReal("nu", val); }
    }
};

// D12(2026-12-03 사용자 결정 「경고 한 줄 — rc 는 그대로」) — 단독 명령이 아는 키 표: 공통 키(parseCommonKey) + assemble 꼴로 줄 때의
//   머리 키(단독 명령은 assemble 과 같은 YAML 을 받는다 — dynain_embed 는 모든 단독 op 이 읽고(2026-12-03 · parseCommonKey)
//   dynamic_relaxation 은 단독에서 쓰지 않지만 도움말 예제가 적는다)
//   + op 키. 모르는 키는 「[op] 모르는 키 X (비슷한 키: Y)」 경고 한 줄. 이 파서들은 들여쓰기와 무관하게 줄마다 키를 읽으므로 표도 하나다
static KooRemapper::YamlKeyGuard standaloneKeys(const char* tag, std::initializer_list<const char*> opKeys) {
    KooRemapper::YamlKeyGuard g(tag, {"model", "base_model", "output", "flatten_includes", "E", "nu",
                                      "operations", "type", "material", "dynain_embed", "dynamic_relaxation"});
    g.add(opKeys);
    return g;
}

// 플랫폼(argbuild)은 구조 op(convert · elform · disconnect)의 설정을 맨 위 `config:` 아래로 감싸 쓴다. 이 파서들은 들여쓰기와 무관하게
//   줄마다 키를 읽어 감싼 안의 키를 그대로 읽고 키 표로 잰다 — 그 감싸기 줄(맨 위 · 값 없음)은 아는 줄이다(D12 · 2026-12-04 사용자 결정
//   「바이너리가 감싸기를 안다」). 예전엔 플랫폼 잡마다 「모르는 키 config」 거짓 경고가 났다. 값을 준 `config: x` · 들여 쓴 `config:` 는
//   감싸기가 아니라 그대로 모르는 키다
static bool isConfigWrapLine(const std::string& ln, const std::string& key, const std::string& val) {
    return key == "config" && val.empty() && !ln.empty() && ln[0] != ' ' && ln[0] != '\t';
}

// operations 가 여러 개인 YAML 은 단독 명령에서 키가 서로 덮여 마지막 항목만 적용됐다
// (quad8 다음 tria6 이면 tria6 만). 조용히 하나만 하지 말고 assemble 로 안내한다.
static bool rejectMultiOperation(const std::string& yamlFile, const char* tag, const ConsoleOutput& console) {
    int n = StandaloneYamlBase::countOperations(yamlFile);
    if (n < 0) {
        console.error(std::string("[") + tag + "] " + yamlFile + " 의 operations 항목 대시 들여쓰기가 일관되지 않습니다 — "
                      "들여쓰기를 확인하세요 / inconsistent '-' indentation in the operations list; check the indentation.");
        console.error(std::string("[") + tag + "] 모든 항목의 '-' 를 같은 열에 맞추세요 / align every item's '-' at the same column.");
        return true;
    }
    if (n <= 1) return false;
    console.error(std::string("[") + tag + "] " + yamlFile + " 에 operations 항목이 " + std::to_string(n) +
                  "개 있습니다 — 단독 명령은 한 항목만 적용합니다 / has " + std::to_string(n) +
                  " operations; a standalone command applies only one.");
    console.error(std::string("[") + tag + "] 'KooRemapper assemble " + yamlFile + "' 로 실행하세요 / run it instead.");
    return true;
}

// output 이 비면 예전엔 입력 모델 경로를 그대로 출력 이름으로 써 사용자 원본을 그 자리에서 덮어썼다
// (assemble 은 같은 설정을 'output not specified' 로 거부). 접미사 자동 생성 같은 기본 이름 규칙은
// 코드 어디에도 없어 '덮어쓰기'가 유일한 동작이었으므로 D3 대로 거절한다.
static bool rejectEmptyOutput(const StandaloneYamlBase& y, const char* tag, const ConsoleOutput& console) {
    if (!y.outputFile.empty()) return false;
    console.error(std::string("[") + tag + "] output 이 비어 있습니다 — 입력 모델을 덮어쓰게 되므로 output 을 지정하세요 / "
                  "output not specified; it would overwrite the input model.");
    return true;
}

// 비유한 값 막기(D7) — 수식·입력이 nan/inf 를 만들면 좌표·두께가 'nan' 토큰으로 그대로 써지고 rc=0 이었다.
// 숫자만 들어가는 블록(*NODE·*ELEMENT·*INITIAL)만 본다 — 제목 줄이 있는 키워드는 'Nan...' 같은 이름을
// 값으로 오해할 수 있어 제외한다.
static bool deckHasNonFinite(const std::string& path, std::string& where) {
    std::ifstream f(path);
    if (!f.is_open()) return false;
    bool numericBlock = false;
    int lineNo = 0;
    std::string ln;
    while (std::getline(f, ln)) {
        ++lineNo;
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        if (!ln.empty() && ln[0] == '*') {
            numericBlock = (ln.compare(0, 5, "*NODE") == 0 ||
                            ln.compare(0, 8, "*ELEMENT") == 0 ||
                            ln.compare(0, 8, "*INITIAL") == 0);
            continue;
        }
        if (!numericBlock || ln.empty() || ln[0] == '$') continue;
        // 숫자 줄에는 nan/inf 의 글자가 없다 — 빠른 걸러내기(큰 덱에서 줄마다 strtod 하지 않도록)
        if (ln.find_first_of("nNiI") == std::string::npos) continue;
        std::istringstream iss(ln);
        std::string tok;
        while (iss >> tok) {
            const char* begin = tok.c_str();
            char* end = nullptr;
            double v = std::strtod(begin, &end);
            if (end == begin + tok.size() && !std::isfinite(v)) {
                where = path + ":" + std::to_string(lineNo) + " '" + tok + "'";
                return true;
            }
        }
    }
    return false;
}

// 이번 writeOutput 이 실제로 쓴 파일 목록. ModelAssembler 는 경로를 내주지 않아 같은 규칙으로 되짚는다 —
//   <prefix>.k        항상
//   <prefix>.dynain   초기응력이 쌓였을 때만 · dynain_embed 면 덱 안에 들어가 따로 쓰지 않는다(모든 단독 op · 2026-12-03)
//   <prefix>_iga_pN.k 덱에 들어간 *INCLUDE 이름으로 찾는다
// 남의 파일은 건드리지 않아야 하므로 '있으면 우리 것' 이 아니라 '이번에 쓴 것' 만 고른다.
static std::vector<std::string> writtenOutputs(const ModelAssembler& assembler, const std::string& outputPrefix) {
    std::vector<std::string> out;
    std::string deck = outputPrefix + ".k";
    out.push_back(deck);
    if (!assembler.getAccumulatedResults().empty() && !assembler.isDynainEmbed()) out.push_back(outputPrefix + ".dynain");
    if (assembler.getIGACount() <= 0) return out;

    size_t slash = outputPrefix.find_last_of("/\\");
    std::string dir = (slash == std::string::npos) ? "" : outputPrefix.substr(0, slash + 1);
    std::string stem = ((slash == std::string::npos) ? outputPrefix : outputPrefix.substr(slash + 1)) + "_iga_p";
    std::ifstream f(deck);
    if (!f.is_open()) return out;
    std::string ln;
    bool afterInclude = false;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = StandaloneYamlBase::trim(ln);
        if (KooRemapper::deckscan::isKeywordLine(ln)) { afterInclude = (tr.compare(0, 8, "*INCLUDE") == 0); continue; }
        if (!afterInclude || tr.empty() || tr[0] == '$') continue;
        afterInclude = false;
        if (tr.size() > stem.size() + 2 && tr.compare(0, stem.size(), stem) == 0 &&
            tr.compare(tr.size() - 2, 2, ".k") == 0) {
            out.push_back(dir + tr);
        }
    }
    return out;
}

// 쓰기 + 비유한 값 확인. ModelAssembler 는 쓰기 전에 노드 좌표를 꺼낼 공개 접근자가 없어 쓴 직후에 보고,
// 발견하면 그 파일을 지워 0 나누기 경로와 같은 결과(에러 메시지 + 결과 파일 없음 + rc=1)로 맞춘다.
// writeOutput 은 <prefix>.k 뿐 아니라 <prefix>.dynain·<prefix>_iga_pN.k 도 함께 쓴다 — .k 만 보고 .k 만 지우면
// nan 초기응력이 든 dynain 이 디스크에 남고(formstrain·indent 는 그쪽이 주 산출물이다) 사용자는 남은 파일을
// 멀쩡한 것으로 오해한다. 그래서 이번에 쓴 파일을 모두 보고, 하나라도 나쁘면 모두 지우고 목록을 찍는다.
static bool writeOutputChecked(ModelAssembler& assembler, const std::string& outputPrefix,
                               const char* tag, ConsoleOutput& console,
                               const std::function<std::string(const std::string&)>& show = {}) {
    // 쓰기 안에서 나온 말(파트별 요소 수 대조·왕복 검증)을 흘리지 않는다 — 부르는 쪽은 쓰기 전에
    // 찍고 비우지 않으므로, 이번 쓰기가 더한 것만 골라 찍는다(전부 찍으면 두 번 나온다).
    // `show` — 찍기 전에 말을 고친다(임시 파일에 쓰는 op 이 임시 이름을 제 이름으로 — apply_carryover_plan)
    auto say = [&](const std::string& s) { return show ? show(s) : s; };
    size_t before = assembler.infoMessages.size();
    assembler.setOpLabel(tag);   // 옮기는 op 관문(B3)이 이 이름으로 말한다
    if (!assembler.writeOutput(outputPrefix)) { console.error(say(assembler.getErrorMessage())); return false; }
    for (size_t m = before; m < assembler.infoMessages.size(); ++m)
        console.println(say(assembler.infoMessages[m]));

    std::vector<std::string> written = writtenOutputs(assembler, outputPrefix);
    std::string where;
    bool bad = false;
    for (const auto& w : written) { if (deckHasNonFinite(w, where)) { bad = true; break; } }
    if (!bad) return true;

    std::string removed;
    for (const auto& w : written) {
        if (std::remove(w.c_str()) == 0) {
            if (!removed.empty()) removed += ", ";
            removed += w;
        }
    }
    console.error(say(std::string("[") + tag + "] 결과에 유한하지 않은 값(nan/inf)이 있습니다: " + where +
                      " — 지운 출력 파일: " + removed +
                      " / non-finite value in the result; removed: " + removed));
    return false;
}

// ── Standalone wrap ─────────────────────────────────────────────────────────
int runWrap(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("wrap", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "wrap", console)) return 1;

    WrapOperation op;

    KooRemapper::YamlIn f(yamlFile, {}, {"target_pid", "center"});   // 논리 줄 — 여러 줄 값과 여러 줄 목록을 한 줄로 읽는다
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다
    auto keyGuard = standaloneKeys("wrap", {"target_pid", "axis", "tension", "center"});
    std::string ln;
    while (std::getline(f, ln)) {
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0] == '#') continue;
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        y.parseCommonKey(key, val);
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄

        if (key == "target_pid") {
            if (!val.empty() && val.front() == '[') {
                std::string inner = val.substr(1, val.size() - 2);
                std::istringstream iss(inner);
                std::string tok;
                while (std::getline(iss, tok, ',')) {
                    op.targetPids.push_back(yamlInt("target_pid", y.trim(tok)));
                }
            } else {
                op.targetPids.push_back(yamlInt("target_pid", val));
            }
        } else if (key == "axis") {
            op.axis = val;
        } else if (key == "tension") {
            op.tension = yamlReal("tension", val);
        } else if (key == "center") {   // 괄호 목록 꼴로 수 둘(사용자 결정 Q5 — 그 밖은 rc 1 · 예전엔 말없이 자동 중심)
            const std::vector<double> c = yamlRealList("center", val, 2);
            op.centerA = c[0];
            op.centerB = c[1];
            op.autoCenter = false;
        }
    }
    f.close();

    if (rejectEmptyOutput(y, "wrap", console)) return 1;
    if (op.targetPids.empty()) { console.error("No target_pid specified"); return 1; }
    for (int pid : op.targetPids)   // 2026-12-22 — 예전엔 0 · 음수를 요소 없는 층으로 받아 rc 0
        if (pid <= 0) { console.error("wrap: target_pid 의 " + std::to_string(pid) + " 은 파트 번호가 아니다(1 이상)"); return 1; }
    if (op.tension == 0.0) { console.error("tension must be non-zero"); return 1; }

    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(y.resolvePath(y.modelFile))) {
        console.error(assembler.getErrorMessage()); return 1;
    }
    if (!assembler.applyWrap(op, y.matE, y.matNu)) {
        console.error(assembler.getErrorMessage()); return 1;
    }
    for (auto& msg : assembler.infoMessages) console.info(msg);
    if (!writeOutputChecked(assembler, y.getOutputPrefix(), "wrap", console)) return 1;
    console.success("Wrap output: " + y.getOutputPrefix() + ".k");
    return 0;
}

// ── Standalone update ───────────────────────────────────────────────────────
int runUpdate(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("update", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "update", console)) return 1;

    UpdateOperation op;

    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다
    auto keyGuard = standaloneKeys("update", {"dynain"});
    std::string ln;
    while (std::getline(f, ln)) {
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0] == '#') continue;
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        y.parseCommonKey(key, val);
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄

        if (key == "dynain") {
            op.dynainFile = val;
        }
    }
    f.close();

    if (y.modelFile.empty()) { console.error("[update] model not specified"); return 1; }
    if (op.dynainFile.empty()) { console.error("[update] dynain not specified"); return 1; }

    if (rejectEmptyOutput(y, "update", console)) return 1;

    // Resolve paths
    std::string modelPath = y.resolvePath(y.modelFile);
    op.dynainFile = y.resolvePath(op.dynainFile);
    std::string outputPrefix = y.getOutputPrefix();

    console.println("[update] Model: " + modelPath);
    console.println("[update] Dynain: " + op.dynainFile);

    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) {
        console.error(assembler.getErrorMessage()); return 1;
    }
    if (!assembler.applyUpdate(op)) {
        console.error(assembler.getErrorMessage()); return 1;
    }
    for (auto& msg : assembler.infoMessages) console.info(msg);
    if (!writeOutputChecked(assembler, outputPrefix, "update", console)) return 1;
    console.success("Update output: " + outputPrefix + ".k");
    return 0;
}

// 파트 하나만 받는 처리를 파트마다 — assemble 이 펴는 규칙 그대로(AssemblyConfigReader::perPart · 2026-12-22). 못 펴는 목록과 틀린 값은 [ERROR] 한 줄과
// 빈 목록(부르는 쪽이 rc 1). 값 검사는 한 번 — 편 것끼리는 파트 번호만 다르다
template <typename Op>
static std::vector<AssemblyOperation> perPartLikeAssemble(AssemblyOperation::Type type, Op AssemblyOperation::*member, const Op& op,
                                                          const char* tag, ConsoleOutput& console, const std::string& pidRefsRaw = std::string()) {
    AssemblyOperation aop;
    aop.type = type;
    aop.*member = op;
    aop.pidRefsRaw = pidRefsRaw;
    parsePidRefPolicy(pidRefsRaw, aop.pidRefs);
    try {
        auto ops = AssemblyConfigReader::perPart(aop);
        AssemblyConfigReader::validateOperation(ops.front(), 0);
        return ops;
    } catch (const std::exception& e) {
        console.error(std::string("[") + tag + "] " + e.what());
        return {};
    }
}

// 편 처리를 차례로 건다 — 파트마다 「PID 3(목록 2/2)」 한 줄과 그 파트의 글. 다음 파트 앞에서 noteOpFinished 로 이 파트가 지은 요소에 이름을 달아
// 뒤 파트가 앞 파트의 산출을 보는 것이 assemble 항목 여럿과 같다. 한 파트라도 멈추면 false(부르는 쪽이 아무것도 쓰지 않고 rc 1)
template <typename Fn>
static bool applyPerPart(const std::vector<AssemblyOperation>& ops, const char* tag, ModelAssembler& assembler, ConsoleOutput& console, Fn apply) {
    for (size_t k = 0; k < ops.size(); ++k) {
        if (!ops[k].partNote.empty()) console.println(std::string("[") + tag + "] " + ops[k].partNote);
        if (!apply(ops[k])) {
            console.error((ops[k].partNote.empty() ? "" : ops[k].partNote + " — ") + assembler.getErrorMessage());
            return false;
        }
        for (const auto& msg : assembler.infoMessages) console.println(msg);
        if (k + 1 == ops.size()) break;
        assembler.infoMessages.clear();
        assembler.noteOpFinished(tag);
    }
    return true;
}

// 단독 명령도 assemble 과 같은 규칙으로 값을 검사한다 — 예전엔 검증 없이 적용해 bend(source 누락)는 SIGSEGV,
// indent(points·r1/r2 누락)는 abort 했고, offset connection_mode: shared·iga element_size: 0 같은 값은 조용히 통과했다.
// pidRefsRaw — op 구조체가 아니라 AssemblyOperation 에 있는 키(pid_refs)의 원문. 빈 값이면 키를 안 준 것이다.
template <typename Op>
static bool validateLikeAssemble(AssemblyOperation::Type type, Op AssemblyOperation::*member, const Op& op,
                                 const char* tag, ConsoleOutput& console,
                                 const std::string& pidRefsRaw = std::string()) {
    AssemblyOperation aop;
    aop.type = type;
    aop.*member = op;
    aop.pidRefsRaw = pidRefsRaw;
    parsePidRefPolicy(pidRefsRaw, aop.pidRefs);
    try {
        AssemblyConfigReader::validateOperation(aop, 0);
    } catch (const std::exception& e) {
        console.error(std::string("[") + tag + "] " + e.what());
        return false;
    }
    return true;
}

// ── Standalone restack ──────────────────────────────────────────────────────
int runRestack(const std::string& yamlFile, ConsoleOutput& console, bool strictNoWrite) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("restack", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "restack", console)) return 1;

    KooRemapper::YamlIn f(yamlFile, KooRemapper::yamlCardBlockKeys());   // 논리 줄(카드 블록은 줄째)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    RestackOperation op;
    // D12 — 맨 위(op) 키와 layers[] 항목 키를 따로 본다
    auto keyGuard = standaloneKeys("restack", {"target_pid", "target_pids", "direction", "element_type", "element_size", "interface_contact",
        "czm_normal", "czm_shear", "drop_height", "pid_start", "pid_refs", "strict_no_write", "layers"});
    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    pidBlock.emptyIsError = true;
    KooRemapper::YamlKeyGuard layerGuard("restack", {"thickness", "num_elements", "nz", "element_type", "title", "name", "pid",
        "czm_normal", "czm_shear", "material_card"});
    // pid_refs 는 AssemblyOperation 쪽 키라 RestackOperation 에 담을 자리가 없다 — 원문을 들고 있다가
    // assemble 과 같은 검증(validateOperation)에 넘긴다. 빈 값 = 키 없음 = strict(기본).
    std::string pidRefsRaw;
    bool inLayers = false;
    int layersIndent = 0;
    bool readingMatCard = false;
    // 블록은 키보다 깊게 들여쓴 줄까지(YAML). 예전엔 ':' 나 '-' 로 시작하는 카드 줄(제목 'Steel: SUS304')에서
    // 끊겨 층 PART mid 가 0 이 됐고, 들여쓰기를 키+2칸으로 가정해 더 깊은 카드는 10열 칸이 밀렸다.
    int matCardKeyIndent = 0;
    int matCardBaseIndent = -1;  // 첫 내용 줄의 들여쓰기
    std::string cardError;       // 카드 값 오류 — 발견 즉시 rc=1 로 끊는다

    // 따옴표 스칼라는 PyYAML 이 긴 값을 '\\' + 줄바꿈으로 접어 내보내므로 줄을 미리 모두 읽어 둔다
    std::vector<std::string> lines;
    {
        std::string raw;
        while (std::getline(f, raw)) {
            if (!raw.empty() && raw.back() == '\r') raw.pop_back();
            lines.push_back(raw);
        }
    }
    f.close();

    // 블록이 끝나는 자리에서 끝 빈 줄을 버린다(YAML clip) — 예전엔 파일 끝에서 한 번만 훑었다
    auto closeMatCard = [&]() {
        // 끝 빈 줄은 어느 chomping 지시자든 버린다 — assemble 과 같은 규칙(위 주석 참고)
        if (readingMatCard && !op.layers.empty())
            KooRemapper::yamlChompBlock(op.layers.back().materialCard, ' ');
        readingMatCard = false;
    };

    for (size_t li = 0; li < lines.size(); ++li) {
        if (!cardError.empty()) { console.error("[restack] " + cardError); return 1; }
        const std::string& ln = lines[li];
        int indent = y.countIndent(ln);
        std::string tr = y.trim(ln);

        // 블록 내용 판정은 assemble(AssemblyConfigReader)과 같은 규칙이다 — 예전엔 여기만
        // '키 열보다 깊으면 내용' 으로 봐 '|4' 같은 명시 들여쓰기 지시자를 사실상 무시했고,
        // 같은 YAML 이 단독은 rc=0 덱, assemble 은 rc=1 로 갈렸다. 빈 줄·'#' 줄 건너뛰기도
        // 블록 읽기 뒤로 옮긴다('#' 로 시작하는 카드 줄은 주석이 아니라 내용이다).
        if (readingMatCard) {
            KooRemapper::YamlBlockLineKind kind =
                KooRemapper::yamlClassifyBlockLine(tr, indent, matCardKeyIndent, matCardBaseIndent);
            if (kind == KooRemapper::YamlBlockLineKind::BLANK) {
                // *MAT_..._TITLE 의 제목 줄 자리면 남긴다(버리면 데이터 줄이 한 줄 밀려 읽힌다).
                // 그 밖의 빈 줄은 버린다 — 남기면 LS-DYNA 가 칸이 모두 0 인 데이터 줄로 읽는다.
                if (!op.layers.empty() &&
                    KooRemapper::yamlCardBlankIsTitleSlot(op.layers.back().materialCard))
                    op.layers.back().materialCard += "\n";
                continue;
            }
            if (kind == KooRemapper::YamlBlockLineKind::TOO_SHALLOW) {
                cardError = KooRemapper::yamlShallowBlockMessage("material_card", indent, matCardBaseIndent);
                continue;
            }
            if (kind == KooRemapper::YamlBlockLineKind::CONTENT) {
                if (matCardBaseIndent < 0) matCardBaseIndent = indent;
                if (!op.layers.empty())
                    op.layers.back().materialCard += ln.substr(matCardBaseIndent) + "\n";
                continue;
            }
            closeMatCard();
        }
        if (tr.empty() || tr[0]=='#') continue;
        if (pidBlock.take(ln, tr, op, "restack", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄

        if (inLayers && indent <= layersIndent && tr.substr(0,2) != "- " && tr != "-") {
            inLayers = false;
        }

        // '-' 만 있는 줄로 여는 층 항목도 정상 YAML 이다 — 키는 다음 줄부터 온다(예전엔
        // '- ' 만 항목으로 보아 그런 층 목록을 하나도 못 읽고 'no layers defined' 로 거부했다)
        if (inLayers && KooRemapper::yamlTrimEdges(KooRemapper::yamlStripComment(tr)) == "-") {
            op.layers.push_back({});
            continue;
        }

        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));
        std::string rawVal = y.trim(tr.substr(cp+1));   // 카드 키는 따옴표를 스스로 푼다

        if (!inLayers) {
            y.parseCommonKey(key, val);
            // op 수준 키도 assemble 과 같은 집합 — 예전엔 interface_contact·element_size·czm_* 를 몰라
            // 같은 YAML 이 명령에 따라 다른 덱이 됐다(매뉴얼은 같은 알고리즘이라고 약속한다)
            if      (readTargetPid(key, val, op, pidBlock, ln, tr)) {}
            else if (key == "direction") op.direction = val;
            else if (key == "element_type") op.elementType = val;
            else if (key == "element_size") { op.elementSize = yamlReal("element_size", val); }
            else if (key == "interface_contact") op.interfaceContact = val;
            else if (key == "czm_normal") { op.czmNormal = yamlReal("czm_normal", val); }
            else if (key == "czm_shear") { op.czmShear = yamlReal("czm_shear", val); }
            else if (key == "drop_height") {   // 값 전체가 수가 아니면(「1,000」 · 「1000mm」 · abc) czm_auto 가 거절한다(J7 · 10차 재검토 R3)
                bool ok = false;
                const double v = KooRemapper::yamlNumberValue(val, ok);
                op.dropHeight = ok ? v : std::nan("");
            }
            else if (key == "pid_start") { op.pidStart = yamlInt("pid_start", val); }
            // pid_refs 는 rc=1 강제의 유일한 탈출구다 — 읽는 자리가 없어 'warn' 이 통하지 않았다.
            // op 구조체(ModelAssembler 가 읽는 자리)와 검증용 원문 둘 다 채운다.
            else if (key == "pid_refs") { op.pidRefs = val; pidRefsRaw = val; }
            // `--strict-no-write` 의 YAML 꼴(2026-12-03 D18) — 참 · 거짓 말고는 거절
            else if (key == "strict_no_write") {
                bool ok = true;
                const bool on = KooRemapper::yamlBoolValue(val, ok);
                if (!ok) { console.error("[restack] strict_no_write 값 '" + val + "' 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라"); return 1; }
                strictNoWrite = strictNoWrite || on;
            }
            else if (key == "layers") { inLayers = true; layersIndent = y.keyIndent(tr, indent); }
            else if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄
            continue;
        }

        // 층 키 — assemble 과 같은 집합을 읽는다. 예전엔 thickness·material_card 만 읽어
        // title 은 'Restack Layer N' 으로, num_elements·element_type 은 무시돼 층 분할이 달라졌다.
        auto applyLayerKey = [&](const std::string& k, const std::string& v,
                                 const std::string& rawV, int blockKeyIndent) {
            RestackLayer& L = op.layers.back();
            if      (k == "thickness")    { L.thickness = yamlReal("thickness", v); }
            else if (k == "num_elements" || k == "nz") { L.numElements = yamlInt(k, v); }
            else if (k == "element_type") L.elementType = v;
            else if (k == "title" || k == "name") L.title = v;
            else if (k == "pid")          { L.pid = yamlInt("pid", v); }
            else if (k == "czm_normal")   { L.czmNormal = yamlReal("czm_normal", v); }
            else if (k == "czm_shear")    { L.czmShear = yamlReal("czm_shear", v); }
            else if (k != "material_card") {   // D12 — 층 항목의 모르는 키
                if (auto m = layerGuard.check(k, "layers[] 항목"); !m.empty()) console.warning(m);
            }
            else if (k == "material_card") {
                // assemble(AssemblyConfigReader)과 같은 규칙 — 블록 지시자 전 종류와 따옴표 스칼라를
                // 똑같이 다룬다. 예전엔 v == "|" 정확 비교라 '|-' 나 따옴표 카드가 그대로 카드가 됐다.
                std::string vv = y.trim(KooRemapper::yamlStripComment(rawV));
                KooRemapper::YamlBlockHeader h = KooRemapper::yamlParseBlockHeader(vv);
                if (h.isBlock) {
                    if (h.folded) { cardError = KooRemapper::yamlFoldedCardMessage("material_card"); return; }
                    readingMatCard = true; matCardKeyIndent = blockKeyIndent;
                    matCardBaseIndent = (h.indent > 0) ? blockKeyIndent + h.indent : -1;
                } else if (vv.empty()) {
                    cardError = "material_card: 값이 비어 있습니다 — '|' 블록이나 따옴표 문자열로 "
                                "카드를 주세요 / empty value";
                } else if (rawV[0] == '"' || rawV[0] == '\'') {
                    std::string joined; size_t endLine = li;
                    if (!KooRemapper::yamlJoinQuotedScalar(lines, li, rawV, joined, endLine)) {
                        cardError = "material_card: 따옴표가 닫히지 않았습니다 / unterminated quoted scalar";
                        return;
                    }
                    li = endLine;
                    L.materialCard = KooRemapper::yamlDecodeQuotedScalar(joined);
                    KooRemapper::yamlChompBlock(L.materialCard, ' ');
                } else {
                    L.materialCard = vv;
                    KooRemapper::yamlChompBlock(L.materialCard, ' ');
                }
            }
        };

        // Layer list
        if (tr.substr(0,2) == "- ") {
            op.layers.push_back({});
            std::string rest = y.trim(tr.substr(2));
            size_t rcp = rest.find(':');
            if (rcp != std::string::npos) {
                std::string rk = y.trim(rest.substr(0, rcp));
                // 예전엔 대시 줄 값의 주석을 안 떼 'material_card: |  # 메모' 층을 카드 없음으로, '"0.2"  # 메모' 를 잘못된 두께로 봤다
                std::string rv = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(rest.substr(rcp+1))));
                applyLayerKey(rk, rv, y.trim(rest.substr(rcp+1)), y.keyIndent(tr, indent));
            }
            continue;
        }
        if (!op.layers.empty()) {
            applyLayerKey(key, val, rawVal, indent);
        }
    }
    // 파일 끝에서 끝난 블록도 chomping 을 적용한다(YAML '|' 는 clip — 끝 빈 줄을 버린다).
    // 남겨 두면 층 카드 뒤 빈 줄이 덱에 그대로 찍혀 같은 YAML 인데 assemble 결과와 달라진다.
    closeMatCard();
    if (!cardError.empty()) { console.error("[restack] " + cardError); return 1; }
    if (!pidBlock.finish("restack", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 — rc 1

    if (y.modelFile.empty()) { console.error("[restack] model not specified"); return 1; }
    std::string modelPath = y.resolvePath(y.modelFile);
    if (rejectEmptyOutput(y, "restack", console)) return 1;
    std::string outputPrefix = y.getOutputPrefix();

    console.println("[restack] Model: " + modelPath);
    const auto ops = perPartLikeAssemble(AssemblyOperation::RESTACK, &AssemblyOperation::restack, op, "restack", console, pidRefsRaw);
    if (ops.empty()) return 1;
    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    assembler.setStrictNoWrite(strictNoWrite);
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    if (!applyPerPart(ops, "restack", assembler, console,
                      [&](const AssemblyOperation& o) { return assembler.applyRestack(o.restack, y.matE, y.matNu); })) return 1;
    {   // `--strict-no-write` — 못 옮긴 자리가 남으면 아무 파일도 쓰지 않고 목록을 콘솔로(마지막 줄은 [ERROR])
        std::vector<std::string> listing;
        const std::string why = assembler.strictNoWriteRefusal(listing);
        if (!why.empty()) {
            for (const auto& l : listing) console.println(l);
            console.error("[restack] " + why);
            return 1;
        }
    }
    if (!writeOutputChecked(assembler, outputPrefix, "restack", console)) return 1;
    console.println("[restack] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone bend ─────────────────────────────────────────────────────────
int runBend(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("bend", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "bend", console)) return 1;

    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    BendOperation op;
    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    auto keyGuard = standaloneKeys("bend", {"target_pid", "target_pids", "plane", "mode", "source", "dat_file", "dat_top", "dat_bottom",
                                            "expression"});
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0]=='#') continue;
        if (pidBlock.take(ln, tr, op, "bend", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        y.parseCommonKey(key, val);
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄
        if      (readTargetPid(key, val, op, pidBlock, ln, tr)) {}
        else if (key == "plane") op.plane = val;
        else if (key == "mode") op.mode = val;
        else if (key == "source") op.source = val;
        else if (key == "dat_file") op.datFile = val;
        else if (key == "dat_top") op.datTop = val;
        else if (key == "dat_bottom") op.datBottom = val;
        else if (key == "expression") op.expression = val;
    }
    f.close();
    if (!pidBlock.finish("bend", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 — rc 1(리뷰 6 · 8)

    if (y.modelFile.empty()) { console.error("[bend] model not specified"); return 1; }
    std::string modelPath = y.resolvePath(y.modelFile);
    if (rejectEmptyOutput(y, "bend", console)) return 1;
    std::string outputPrefix = y.getOutputPrefix();

    console.println("[bend] Model: " + modelPath);
    if (!validateLikeAssemble(AssemblyOperation::BEND, &AssemblyOperation::bend, op, "bend", console)) return 1;
    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    if (!assembler.applyBend(op, y.matE, y.matNu, y.configDir)) { console.error(assembler.getErrorMessage()); return 1; }
    for (const auto& msg : assembler.infoMessages) console.println(msg);
    if (!writeOutputChecked(assembler, outputPrefix, "bend", console)) return 1;
    console.println("[bend] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone indent ───────────────────────────────────────────────────────
int runIndent(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("indent", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "indent", console)) return 1;

    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    IndentOperation op;
    bool inPoints = false;
    int pointsIndent = 0;
    bool inShape = false;

    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    pidBlock.emptyIsError = true;
    auto keyGuard = standaloneKeys("indent", {"target_pid", "target_pids", "plane", "direction", "depth", "r1", "r2", "bottom_ratio", "stress", "shell_thickness", "shape", "points"});
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        int indent = y.countIndent(ln);
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0]=='#') continue;
        if (pidBlock.take(ln, tr, op, "indent", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄

        if (inPoints && indent <= pointsIndent && tr != "-" && tr.substr(0,2) != "- ") {
            inPoints = false;
        }

        if (inPoints && (tr == "-" || tr.substr(0,2) == "- ")) {   // 값 없는 대시 줄(「-」 하나)도 항목(2026-12-13 결정 — rc 1)
            // Parse [x1, x2] — 예전엔 '- [6, 3]   # 메모' 가 ']' 로 끝나지 않아 점을 조용히 버렸다
            std::string rest = y.trim(KooRemapper::yamlStripComment(tr.substr(std::min<size_t>(2, tr.size()))));
            // 괄호 목록 꼴로 수 둘(사용자 결정 Q5 — 그 밖 · 원소 수가 틀리면 rc 1 · 예전엔 그 점을 말없이 버렸고 「[1]」 은 (1, 0) 이었다)
            const std::vector<double> xy = yamlRealList("points", rest, 2);
            op.points.push_back({xy[0], xy[1]});
            continue;
        }

        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        y.parseCommonKey(key, val);
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄
        if      (readTargetPid(key, val, op, pidBlock, ln, tr)) {}
        else if (key == "plane") op.plane = val;
        else if (key == "direction") op.direction = val;
        else if (key == "depth") { op.depth = yamlReal("depth", val); }
        else if (key == "r1") { op.r1 = yamlReal("r1", val); }
        else if (key == "r2") { op.r2 = yamlReal("r2", val); }
        else if (key == "bottom_ratio") { op.bottomRatio = yamlReal("bottom_ratio", val); }
        else if (key == "stress") op.stress = yamlBool(key, val, op.stress);
        else if (key == "shell_thickness") { op.shellThickness = yamlReal("shell_thickness", val); }
        else if (key == "type" && inShape) op.shapeType = val;
        else if (key == "shape") inShape = true;
        else if (key == "points") { inPoints = true; pointsIndent = y.keyIndent(tr, indent); }
    }
    f.close();
    if (!pidBlock.finish("indent", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 — rc 1

    if (y.modelFile.empty()) { console.error("[indent] model not specified"); return 1; }
    std::string modelPath = y.resolvePath(y.modelFile);
    if (rejectEmptyOutput(y, "indent", console)) return 1;
    std::string outputPrefix = y.getOutputPrefix();

    console.println("[indent] Model: " + modelPath);
    const auto ops = perPartLikeAssemble(AssemblyOperation::INDENT, &AssemblyOperation::indent, op, "indent", console);
    if (ops.empty()) return 1;
    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    if (!applyPerPart(ops, "indent", assembler, console,
                      [&](const AssemblyOperation& o) { return assembler.applyIndent(o.indent, y.matE, y.matNu); })) return 1;
    if (!writeOutputChecked(assembler, outputPrefix, "indent", console)) return 1;
    console.println("[indent] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone formstrain ───────────────────────────────────────────────────
int runFormstrain(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("formstrain", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "formstrain", console)) return 1;

    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    FormStrainOperation op;
    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    auto keyGuard = standaloneKeys("formstrain", {"target_pid", "target_pids", "shell_thickness", "min_curvature"});
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0]=='#') continue;
        if (pidBlock.take(ln, tr, op, "formstrain", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        y.parseCommonKey(key, val);
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄
        if      (readTargetPid(key, val, op, pidBlock, ln, tr)) {}
        else if (key == "shell_thickness") { op.shellThickness = yamlReal("shell_thickness", val); }
        else if (key == "min_curvature") { op.minCurvature = yamlReal("min_curvature", val); }
    }
    f.close();
    if (!pidBlock.finish("formstrain", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 — rc 1(리뷰 6 · 8)

    if (y.modelFile.empty()) { console.error("[formstrain] model not specified"); return 1; }
    std::string modelPath = y.resolvePath(y.modelFile);
    if (rejectEmptyOutput(y, "formstrain", console)) return 1;
    std::string outputPrefix = y.getOutputPrefix();

    console.println("[formstrain] Model: " + modelPath);
    const auto ops = perPartLikeAssemble(AssemblyOperation::FORMSTRAIN, &AssemblyOperation::formstrain, op, "formstrain", console);
    if (ops.empty()) return 1;
    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    if (!applyPerPart(ops, "formstrain", assembler, console, [&](const AssemblyOperation& o) { return assembler.applyFormStrain(o.formstrain); })) return 1;
    if (!writeOutputChecked(assembler, outputPrefix, "formstrain", console)) return 1;
    console.println("[formstrain] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone convert (tet10/hex20/quad8/tria6) ────────────────────────────
int runConvert(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("convert", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "convert", console)) return 1;

    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    Tet10ConvertOperation op;
    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    auto keyGuard = standaloneKeys("convert", {"target_pid", "target_pids", "elform", "convert_type"});
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0]=='#') continue;
        if (pidBlock.take(ln, tr, op, "convert", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        if (isConfigWrapLine(ln, key, val)) continue;   // 플랫폼의 `config:` 감싸기 — 안의 키는 아래로 읽는다
        y.parseCommonKey(key, val);
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄
        if      (readTargetPid(key, val, op, pidBlock, ln, tr)) {}
        else if (key == "elform") { op.elform = yamlInt("elform", val); }
        else if (key == "convert_type" || key == "type") op.convertType = val;
    }
    f.close();
    if (!pidBlock.finish("convert", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 — rc 1(리뷰 6 · 8)

    if (y.modelFile.empty()) { console.error("[convert] model not specified"); return 1; }
    std::string modelPath = y.resolvePath(y.modelFile);
    if (rejectEmptyOutput(y, "convert", console)) return 1;
    std::string outputPrefix = y.getOutputPrefix();

    console.println("[convert] Model: " + modelPath);
    console.println("[convert] Type: " + op.convertType);
    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    if (!assembler.applyTet10Convert(op)) {   // target_pids 는 한 처리로(2026-12-06 · G2 — 나눠 쓰는 섹션)
        console.error(assembler.getErrorMessage()); return 1;
    }
    for (const auto& msg : assembler.infoMessages) console.println(msg);
    if (!writeOutputChecked(assembler, outputPrefix, "convert", console)) return 1;
    console.println("[convert] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone refine ───────────────────────────────────────────────────────
int runRefine(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("refine", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "refine", console)) return 1;

    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    RefineOperation op;
    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    auto keyGuard = standaloneKeys("refine", {"target_pid", "target_pids", "ratio"});
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0]=='#') continue;
        if (pidBlock.take(ln, tr, op, "refine", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        y.parseCommonKey(key, val);
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄
        if      (readTargetPid(key, val, op, pidBlock, ln, tr)) {}
        else if (key == "ratio") { op.ratio = yamlInt("ratio", val); }
    }
    f.close();
    if (!pidBlock.finish("refine", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 — rc 1(리뷰 6 · 8)

    if (y.modelFile.empty()) { console.error("[refine] model not specified"); return 1; }
    std::string modelPath = y.resolvePath(y.modelFile);
    if (rejectEmptyOutput(y, "refine", console)) return 1;
    std::string outputPrefix = y.getOutputPrefix();

    console.println("[refine] Model: " + modelPath);
    const auto ops = perPartLikeAssemble(AssemblyOperation::REFINE, &AssemblyOperation::refine, op, "refine", console);
    if (ops.empty()) return 1;
    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    if (!applyPerPart(ops, "refine", assembler, console, [&](const AssemblyOperation& o) { return assembler.applyRefine(o.refine); })) return 1;
    if (!writeOutputChecked(assembler, outputPrefix, "refine", console)) return 1;
    console.println("[refine] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone elform ───────────────────────────────────────────────────────
int runElform(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("elform", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "elform", console)) return 1;

    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    ElformOperation op;
    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    auto keyGuard = standaloneKeys("elform", {"target_pid", "target_pids", "target_elform"});
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0]=='#') continue;
        if (pidBlock.take(ln, tr, op, "elform", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        if (isConfigWrapLine(ln, key, val)) continue;   // 플랫폼의 `config:` 감싸기 — 안의 키는 아래로 읽는다
        y.parseCommonKey(key, val);
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄
        if      (readTargetPid(key, val, op, pidBlock, ln, tr)) {}
        else if (key == "target_elform") op.targetElform = val;
    }
    f.close();
    if (!pidBlock.finish("elform", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 — rc 1(리뷰 6 · 8)

    if (y.modelFile.empty()) { console.error("[elform] model not specified"); return 1; }
    std::string modelPath = y.resolvePath(y.modelFile);
    if (rejectEmptyOutput(y, "elform", console)) return 1;
    std::string outputPrefix = y.getOutputPrefix();

    console.println("[elform] Model: " + modelPath);
    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    if (!assembler.applyElform(op)) {   // target_pids 는 한 처리로(2026-12-06 · G2 — 나눠 쓰는 섹션)
        console.error(assembler.getErrorMessage()); return 1;
    }
    for (const auto& msg : assembler.infoMessages) console.println(msg);
    if (!writeOutputChecked(assembler, outputPrefix, "elform", console)) return 1;
    console.println("[elform] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone disconnect ───────────────────────────────────────────────────
int runDisconnect(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("disconnect", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "disconnect", console)) return 1;

    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    DisconnectOperation op;
    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    pidBlock.emptyIsError = true;
    auto keyGuard = standaloneKeys("disconnect", {"target_pid", "target_pids", "mode", "cohesive_part_id", "failure_strain"});
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0]=='#') continue;
        if (pidBlock.take(ln, tr, op, "disconnect", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        if (isConfigWrapLine(ln, key, val)) continue;   // 플랫폼의 `config:` 감싸기 — 안의 키는 아래로 읽는다
        y.parseCommonKey(key, val);
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄
        if      (readTargetPid(key, val, op, pidBlock, ln, tr)) {}
        else if (key == "mode") op.mode = val;
        else if (key == "cohesive_part_id") { op.cohesivePartId = yamlInt("cohesive_part_id", val); }
        else if (key == "failure_strain") { op.failureStrain = yamlReal("failure_strain", val); }
    }
    f.close();
    if (!pidBlock.finish("disconnect", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 — rc 1

    if (y.modelFile.empty()) { console.error("[disconnect] model not specified"); return 1; }
    std::string modelPath = y.resolvePath(y.modelFile);
    if (rejectEmptyOutput(y, "disconnect", console)) return 1;
    std::string outputPrefix = y.getOutputPrefix();

    console.println("[disconnect] Model: " + modelPath);
    const auto ops = perPartLikeAssemble(AssemblyOperation::DISCONNECT, &AssemblyOperation::disconnect, op, "disconnect", console);
    if (ops.empty()) return 1;
    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    if (!applyPerPart(ops, "disconnect", assembler, console,
                      [&](const AssemblyOperation& o) { return assembler.applyDisconnect(o.disconnect); })) return 1;
    if (!writeOutputChecked(assembler, outputPrefix, "disconnect", console)) return 1;
    console.println("[disconnect] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone iga ──────────────────────────────────────────────────────────
int runIga(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("iga", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "iga", console)) return 1;

    KooRemapper::YamlIn f(yamlFile, {}, {"targets/target_pids", "scan_element_size", "scan_offset"});   // 논리 줄 — 여러 줄 값과 여러 줄 목록을 한 줄로 읽는다
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    IGAOperation igaOp;
    // D12 — 맨 위 키와 targets[] 항목 키를 따로 본다
    auto keyGuard = standaloneKeys("iga", {"targets", "scan_element_size", "scan_offset"});
    KooRemapper::YamlKeyGuard targetGuard("iga", {"target_pid", "target_pids", "target_name", "exclude_name", "element_size",
        "element_size_r", "element_size_s", "element_size_t", "offset", "bbox_scale", "bbox_scale_r", "bbox_scale_s", "bbox_scale_t",
        "ir", "styp", "tollg", "pr", "ps", "pt", "nisr", "niss", "nist"});
    bool inTargets = false;
    int targetsIndent = 0;
    bool inTargetItem = false;

    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        int indent = y.countIndent(ln);
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0]=='#') continue;

        if (inTargets && indent <= targetsIndent && tr.substr(0,2) != "- ") {
            inTargets = false;
            inTargetItem = false;
        }

        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        if (!inTargets) {
            y.parseCommonKey(key, val);
            if (key == "targets") { inTargets = true; targetsIndent = y.keyIndent(tr, indent); }
            else if (key == "scan_element_size") igaOp.scanElementSize = KooRemapper::yamlRealSeries(key, val);
            else if (key == "scan_offset") igaOp.scanOffset = KooRemapper::yamlRealSeries(key, val);
            else if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄
            continue;
        }

        // 대상 한 항목의 키 — 대시 줄(- key: v)과 하위 줄에 같은 규칙. 예전엔 대시 줄은 target_pid·target_pids·element_size 만,
        // 둘 다 target_name·exclude_name 을 몰라 이름 지정 대상이 'part 0' 으로 실패했다(assemble 경로는 지원).
        auto applyTargetKey = [&](KooRemapper::IGATargetConfig& t, const std::string& k, const std::string& v) {
            if      (k == "target_pid") { t.targetPid = yamlInt("target_pid", v); }
            else if (k == "target_pids") {
                // Parse inline list: [1, 2, 3] or "1 2 3"
                std::string s = v;
                if (!s.empty() && s.front() == '[') s = s.substr(1);
                if (!s.empty() && s.back()  == ']') s.pop_back();
                std::replace(s.begin(), s.end(), ',', ' ');
                std::istringstream ss(s);
                std::string tok; while (ss >> tok) t.targetPids.push_back(yamlInt("target_pids", tok));   // 칸마다 정수 전체(Q3)
            }
            else if (k == "target_name") t.targetName = v;
            else if (k == "exclude_name") t.excludeName = v;
            else if (k == "element_size") { t.elementSize = yamlReal("element_size", v); }
            else if (k == "element_size_r") { t.elementSizeR = yamlReal("element_size_r", v); }
            else if (k == "element_size_s") { t.elementSizeS = yamlReal("element_size_s", v); }
            else if (k == "element_size_t") { t.elementSizeT = yamlReal("element_size_t", v); }
            else if (k == "offset") { t.offset = yamlReal("offset", v); }
            else if (k == "bbox_scale") { t.bboxScale = yamlReal("bbox_scale", v); }
            else if (k == "bbox_scale_r") { t.bboxScaleR = yamlReal("bbox_scale_r", v); }
            else if (k == "bbox_scale_s") { t.bboxScaleS = yamlReal("bbox_scale_s", v); }
            else if (k == "bbox_scale_t") { t.bboxScaleT = yamlReal("bbox_scale_t", v); }
            else if (k == "ir") { t.ir = yamlInt("ir", v); }
            else if (k == "styp") { t.styp = yamlInt("styp", v); }
            else if (k == "tollg") { t.tollg = yamlReal("tollg", v); }
            else if (k == "pr") { t.pr = yamlInt("pr", v); }
            else if (k == "ps") { t.ps = yamlInt("ps", v); }
            else if (k == "pt") { t.pt = yamlInt("pt", v); }
            else if (k == "nisr") { t.nisr = yamlInt("nisr", v); }
            else if (k == "niss") { t.niss = yamlInt("niss", v); }
            else if (k == "nist") { t.nist = yamlInt("nist", v); }
            else if (auto m = targetGuard.check(k, "targets[] 항목"); !m.empty()) console.warning(m);   // D12
        };

        if (tr.substr(0,2) == "- " && indent > targetsIndent) {
            igaOp.targets.push_back({});
            inTargetItem = true;
            std::string rest = y.trim(tr.substr(2));
            size_t rcp = rest.find(':');
            if (rcp != std::string::npos) {
                std::string rk = y.trim(rest.substr(0, rcp));
                std::string rv = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(rest.substr(rcp+1))));
                applyTargetKey(igaOp.targets.back(), rk, rv);
            }
            continue;
        }

        if (inTargetItem && !igaOp.targets.empty()) {
            applyTargetKey(igaOp.targets.back(), key, val);
        }
    }
    f.close();

    if (y.modelFile.empty()) { console.error("[iga] model not specified"); return 1; }
    std::string modelPath = y.resolvePath(y.modelFile);
    if (rejectEmptyOutput(y, "iga", console)) return 1;
    std::string outputPrefix = y.getOutputPrefix();

    // Expand target_pids into individual single-pid targets
    {
        std::vector<KooRemapper::IGATargetConfig> expanded;
        for (auto& t : igaOp.targets) {
            if (!t.targetPids.empty()) {
                for (int pid : t.targetPids) {
                    auto copy = t;
                    copy.targetPid = pid;
                    copy.targetPids.clear();
                    expanded.push_back(copy);
                }
            } else {
                expanded.push_back(t);
            }
        }
        igaOp.targets = std::move(expanded);
    }

    console.println("[iga] Model: " + modelPath);
    console.println("[iga] Targets: " + std::to_string(igaOp.targets.size()));
    if (!validateLikeAssemble(AssemblyOperation::IGA, &AssemblyOperation::iga, igaOp, "iga", console)) return 1;
    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    if (!assembler.applyIGA(igaOp, outputPrefix)) { console.error(assembler.getErrorMessage()); return 1; }
    for (const auto& msg : assembler.infoMessages) console.println(msg);
    if (!writeOutputChecked(assembler, outputPrefix, "iga", console)) return 1;
    console.println("[iga] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone warpage ──────────────────────────────────────────────────────
int runWarpage(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("warpage", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "warpage", console)) return 1;

    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    WarpageOperation op;
    KooRemapper::YamlKeyGuard bboxGuard("warpage", {"x_min", "x_max", "y_min", "y_max"});
    bool inDataBbox = false;
    int dataBboxIndent = 0;

    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    auto keyGuard = standaloneKeys("warpage", {"target_pid", "target_pids", "dat_file", "plane", "deflection_axis", "unit", "mask_value", "noise_threshold", "morph_factor", "mode", "finite_strain", "outside_behavior", "debug", "debug_prefix", "data_bbox"});
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        int indent = y.countIndent(ln);
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0]=='#') continue;
        if (pidBlock.take(ln, tr, op, "warpage", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄

        if (inDataBbox && indent <= dataBboxIndent) inDataBbox = false;

        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));

        if (inDataBbox) {
            if      (key == "x_min") { op.dataBboxXmin = yamlReal("x_min", val); op.hasDataBbox = true; }
            else if (key == "x_max") { op.dataBboxXmax = yamlReal("x_max", val); op.hasDataBbox = true; }
            else if (key == "y_min") { op.dataBboxYmin = yamlReal("y_min", val); op.hasDataBbox = true; }
            else if (key == "y_max") { op.dataBboxYmax = yamlReal("y_max", val); op.hasDataBbox = true; }
            else if (auto m = bboxGuard.check(key, "data_bbox 아래"); !m.empty()) console.warning(m);   // D12
            continue;
        }

        y.parseCommonKey(key, val);
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄
        // target_pid · target_pids — 다른 단독 op 과 같은 값 함수(all · N · N-M · [목록] · 「- N」 블록). 목록이면 그 파트들을 한 판으로
        //   (2026-12-04 · 사용자 결정 「여러 파트를 한 판으로」 — 예전엔 target_pid 를 stoi 하나로 읽고 target_pids 는 모르는 키였다)
        if      (readTargetPid(key, val, op, pidBlock, ln, tr)) {}
        else if (key == "dat_file") op.datFile = val;
        else if (key == "plane") op.plane = val;
        else if (key == "deflection_axis") op.deflectionAxis = val;
        else if (key == "unit") op.unit = val;
        else if (key == "mask_value") { op.maskValue = yamlReal("mask_value", val); }
        else if (key == "noise_threshold") { op.noiseThreshold = yamlReal("noise_threshold", val); }
        else if (key == "morph_factor") { op.morphFactor = yamlReal("morph_factor", val); }
        else if (key == "mode") op.mode = val;
        else if (key == "finite_strain") op.useFiniteStrain = yamlBool(key, val, op.useFiniteStrain);
        else if (key == "outside_behavior") op.outsideBehavior = val;
        else if (key == "debug") op.debug = yamlBool(key, val, op.debug);
        else if (key == "debug_prefix") op.debugPrefix = val;
        else if (key == "data_bbox") { inDataBbox = true; dataBboxIndent = y.keyIndent(tr, indent); }
    }
    f.close();
    if (!pidBlock.finish("warpage", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 — rc 1

    if (y.modelFile.empty()) { console.error("[warpage] model not specified"); return 1; }
    std::string modelPath = y.resolvePath(y.modelFile);
    if (rejectEmptyOutput(y, "warpage", console)) return 1;
    std::string outputPrefix = y.getOutputPrefix();

    console.println("[warpage] Model: " + modelPath);
    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    // ★진단 셋(debug: true)은 덱보다 먼저 쓴다 — 무엇이든 쓰기 전에 덱 산출 · 진단 셋을 입력과 견준다(2026-11-08 · 6차 검토 G4).
    //   예전엔 진단 셋(과 없던 그 폴더)을 써 두고 덱 쓰기에서야 「output == model」 로 멈췄다. assemble 의 관문을 그 한 처리로 부른다
    {
        AssemblyOperation one;
        one.type = AssemblyOperation::WARPAGE;
        one.warpage = op;
        if (!assembler.planRunWrites({one}, y.configDir, outputPrefix, "warpage")) {
            console.error(assembler.getErrorMessage());
            return 1;
        }
    }
    if (!assembler.applyWarpage(op, y.matE, y.matNu, y.configDir)) { console.error(assembler.getErrorMessage()); return 1; }
    for (const auto& msg : assembler.infoMessages) console.println(msg);
    if (!writeOutputChecked(assembler, outputPrefix, "warpage", console)) return 1;
    console.println("[warpage] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone offset ───────────────────────────────────────────────────────
int runOffset(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("offset", tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, "offset", console)) return 1;

    KooRemapper::YamlIn f(yamlFile, KooRemapper::yamlCardBlockKeys());   // 논리 줄(카드 블록은 줄째)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    OffsetOperation op;
    bool readingMatCard = false;
    bool readingCzmMatCard = false;
    // 블록은 키보다 깊게 들여쓴 줄까지, 기준 들여쓰기는 첫 내용 줄(YAML) — 키+2칸 가정은 더 깊은 카드의 10열 칸을 밀었다
    int matCardKeyIndent = 0;
    int matCardBaseIndent = -1;
    // material_cards: 층마다 다른 재질 목록 — assemble 은 읽는데 여기선 빠져, 층 PART 가 없는 MID 를 가리켰다
    bool inMatCardsList = false;
    bool readingMatCardsItem = false;
    int matCardsKeyIndent = 0;
    bool sawMatCardsKey = false;   // material_cards 를 줬는데 카드가 0개면 조용히 넘기지 않는다
    std::string cardError;         // 카드 값 오류 — 발견 즉시 rc=1 로 끊는다

    // 따옴표 스칼라는 PyYAML 이 긴 값을 '\\' + 줄바꿈으로 접어 내보내므로 줄을 미리 모두 읽어 둔다
    std::vector<std::string> lines;
    {
        std::string raw;
        while (std::getline(f, raw)) {
            if (!raw.empty() && raw.back() == '\r') raw.pop_back();
            lines.push_back(raw);
        }
    }
    f.close();

    size_t li = 0;   // 따옴표 스칼라가 여러 줄에 걸치면 아래 람다가 이 값을 건너뛴다

    std::string matCardKeyName = "material_card";   // 얕은 내용 줄 메시지에 쓸 카드 키 이름
    // 블록이 끝날 때 chomping 을 적용한다 — assemble 과 같게 끝 빈 줄을 버린다(clip/strip)
    auto closeOffsetCard = [&]() {
        // 끝 빈 줄은 어느 chomping 지시자든 버린다 — assemble 과 같은 규칙
        if (readingMatCard)            KooRemapper::yamlChompBlock(op.materialCard, ' ');
        else if (readingCzmMatCard)    KooRemapper::yamlChompBlock(op.czmMaterialCard, ' ');
        else if (readingMatCardsItem && !op.materialCards.empty())
            KooRemapper::yamlChompBlock(op.materialCards.back(), ' ');
        readingMatCard = false;
        readingCzmMatCard = false;
        readingMatCardsItem = false;
    };
    // 카드 키 한 줄 — 블록 머리표 전 종류와 따옴표 스칼라를 assemble 과 같은 규칙으로 읽는다
    auto startOffsetCard = [&](const char* keyName, const std::string& rawV, int blockKeyIndent,
                               std::string& dst, bool& readingFlag) {
        std::string vv = y.trim(KooRemapper::yamlStripComment(rawV));
        KooRemapper::YamlBlockHeader h = KooRemapper::yamlParseBlockHeader(vv);
        if (h.isBlock) {
            if (h.folded) { cardError = KooRemapper::yamlFoldedCardMessage(keyName); return; }
            readingFlag = true; matCardKeyIndent = blockKeyIndent;
            matCardBaseIndent = (h.indent > 0) ? blockKeyIndent + h.indent : -1;
            matCardKeyName = keyName;
            return;
        }
        if (vv.empty()) {
            cardError = std::string(keyName) + ": 값이 비어 있습니다 — '|' 블록이나 따옴표 문자열로 "
                        "카드를 주세요 / empty value";
            return;
        }
        if (rawV[0] == '"' || rawV[0] == '\'') {
            std::string joined; size_t endLine = li;
            if (!KooRemapper::yamlJoinQuotedScalar(lines, li, rawV, joined, endLine)) {
                cardError = std::string(keyName) + ": 따옴표가 닫히지 않았습니다 / unterminated quoted scalar";
                return;
            }
            li = endLine;
            dst = KooRemapper::yamlDecodeQuotedScalar(joined);
        } else {
            dst = vv;
        }
        KooRemapper::yamlChompBlock(dst, ' ');
    };

    // 원 파트는 source_pid 하나 또는 target_pid(s)(assemble 과 같은 값 규칙 · 여럿이면 파트마다 · 2026-12-22)
    PidPick pick;
    PidBlock pidBlock;   // target_pid(s) 블록 목록(값이 빈 키 아래 「- N」 줄)
    pidBlock.emptyIsError = true;
    bool sawSourcePid = false;
    auto keyGuard = standaloneKeys("offset", {"source_pid", "target_pid", "target_pids", "material_cards", "offset_direction", "thickness", "thickness_formula", "num_layers", "use_local_normals", "element_type", "connection_mode", "czm_part_id", "czm_mid", "prestress_mode", "inner_offset", "outer_offset", "new_pid", "new_secid", "new_mid", "part_title", "shell_thickness", "shell_offset", "material_card", "czm_material_card", "bbox_xmin", "bbox_xmax", "bbox_ymin", "bbox_ymax", "bbox_zmin", "bbox_zmax", "node_id_min", "node_id_max", "element_id_min", "element_id_max"});
    for (li = 0; li < lines.size(); ++li) {
        if (!cardError.empty()) { console.error("[offset] " + cardError); return 1; }
        const std::string& ln = lines[li];
        int indent = y.countIndent(ln);
        std::string tr = y.trim(ln);
        // 블록 내용 판정은 assemble(AssemblyConfigReader)·단독 restack 과 같은 규칙이다.
        // '#' 로 시작하는 줄도 블록 안에서는 주석이 아니라 카드 내용이고, 빈 줄은 양쪽 다 버린다.
        if (readingMatCard || readingCzmMatCard || readingMatCardsItem) {
            KooRemapper::YamlBlockLineKind kind =
                KooRemapper::yamlClassifyBlockLine(tr, indent, matCardKeyIndent, matCardBaseIndent);
            if (kind == KooRemapper::YamlBlockLineKind::BLANK) continue;
            if (kind == KooRemapper::YamlBlockLineKind::TOO_SHALLOW) {
                cardError = KooRemapper::yamlShallowBlockMessage(matCardKeyName, indent, matCardBaseIndent);
                continue;
            }
            if (kind == KooRemapper::YamlBlockLineKind::CONTENT) {
                if (matCardBaseIndent < 0) matCardBaseIndent = indent;
                std::string content = ln.substr(matCardBaseIndent) + "\n";
                if (readingMatCard)            op.materialCard += content;
                else if (readingCzmMatCard)    op.czmMaterialCard += content;
                else if (!op.materialCards.empty()) op.materialCards.back() += content;
                continue;
            }
            // 블록 끝 — material_cards 항목은 아래 목록 처리가 다음 '- |' 를 보고 닫는다
            if (!readingMatCardsItem) closeOffsetCard();
        }

        if (tr.empty() || tr[0]=='#') continue;
        if (pidBlock.take(ln, tr, pick, "offset", console)) continue;   // target_pid(s) 블록 목록의 「- N」 줄

        if (inMatCardsList) {
            // 예전엔 '- |   # 메모' 항목을 못 알아봐 목록이 끊기고 층 재질이 빠졌다.
            // 대시를 키와 같은 열에 쓰는 블록 목록도 YAML 에서 합법인데 '>' 로 걸러 통째로 버렸다(D4).
            // '- |-' '- |2' 처럼 지시자가 붙은 항목도 같은 블록이다.
            std::string item = y.trim(KooRemapper::yamlStripComment(tr));
            KooRemapper::YamlBlockHeader ih;
            if (!item.empty() && item[0] == '-')
                ih = KooRemapper::yamlParseBlockHeader(y.trim(item.substr(1)));
            if (indent >= matCardsKeyIndent && ih.isBlock) {
                if (ih.folded) { console.error("[offset] " + KooRemapper::yamlFoldedCardMessage("material_cards")); return 1; }
                closeOffsetCard();
                op.materialCards.emplace_back();
                readingMatCardsItem = true;
                matCardKeyIndent = indent;
                matCardBaseIndent = (ih.indent > 0) ? indent + ih.indent : -1;
                matCardKeyName = "material_cards";
                continue;
            }
            closeOffsetCard();
            inMatCardsList = false;
        }

        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));
        std::string rawVal = y.trim(tr.substr(cp+1));   // 카드 키는 따옴표를 스스로 푼다

        y.parseCommonKey(key, val);
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12 — 모르는 키 경고 한 줄
        if      (key == "source_pid") { op.sourcePid = yamlInt("source_pid", val); sawSourcePid = true; }
        else if (readTargetPid(key, val, pick, pidBlock, ln, tr)) {}
        else if (key == "material_cards" && val.empty()) { inMatCardsList = true; sawMatCardsKey = true; matCardsKeyIndent = y.keyIndent(tr, indent); }
        else if (key == "offset_direction") { if (!val.empty()) op.offsetDirection = val; }   // 비우면 안 적은 것(+normal)
        else if (key == "thickness") { op.thickness = yamlReal("thickness", val); }
        else if (key == "thickness_formula") op.thicknessFormula = val;
        else if (key == "num_layers") { op.numLayers = yamlInt("num_layers", val); }
        else if (key == "use_local_normals") op.useLocalNormals = yamlBool(key, val, op.useLocalNormals);
        else if (key == "element_type") op.elementType = val;
        else if (key == "connection_mode") op.connectionMode = val;
        else if (key == "czm_part_id") { op.czmPartId = yamlInt("czm_part_id", val); }
        else if (key == "czm_mid") { op.czmMid = yamlInt("czm_mid", val); }
        else if (key == "prestress_mode") op.prestressMode = val;
        else if (key == "inner_offset") { op.innerOffset = yamlReal("inner_offset", val); }
        else if (key == "outer_offset") { op.outerOffset = yamlReal("outer_offset", val); }
        else if (key == "new_pid") { op.newPid = yamlInt("new_pid", val); }
        else if (key == "new_secid") { op.newSecid = yamlInt("new_secid", val); }
        else if (key == "new_mid") { op.newMid = yamlInt("new_mid", val); }
        else if (key == "part_title") op.partTitle = val;
        else if (key == "shell_thickness") { op.shellThickness = yamlReal("shell_thickness", val); }
        else if (key == "shell_offset") { op.shellOffset = yamlReal("shell_offset", val); }
        // 예전엔 val == "|" 정확 비교라 '|-' 나 따옴표 카드가 else 로 빠져 아예 버려졌다 —
        // 카드 없이 돌면 층 PART 가 덱에 없는 MID 를 가리킨다
        else if (key == "material_card") { startOffsetCard("material_card", rawVal, y.keyIndent(tr, indent), op.materialCard, readingMatCard); }
        else if (key == "czm_material_card") { startOffsetCard("czm_material_card", rawVal, y.keyIndent(tr, indent), op.czmMaterialCard, readingCzmMatCard); }
        // Region selection
        else if (key == "bbox_xmin") { op.region.xMin = yamlReal("bbox_xmin", val); op.region.useBoundingBox = true; }
        else if (key == "bbox_xmax") { op.region.xMax = yamlReal("bbox_xmax", val); op.region.useBoundingBox = true; }
        else if (key == "bbox_ymin") { op.region.yMin = yamlReal("bbox_ymin", val); op.region.useBoundingBox = true; }
        else if (key == "bbox_ymax") { op.region.yMax = yamlReal("bbox_ymax", val); op.region.useBoundingBox = true; }
        else if (key == "bbox_zmin") { op.region.zMin = yamlReal("bbox_zmin", val); op.region.useBoundingBox = true; }
        else if (key == "bbox_zmax") { op.region.zMax = yamlReal("bbox_zmax", val); op.region.useBoundingBox = true; }
        else if (key == "node_id_min") { op.region.nodeIdMin = yamlInt("node_id_min", val); }
        else if (key == "node_id_max") { op.region.nodeIdMax = yamlInt("node_id_max", val); }
        else if (key == "element_id_min") { op.region.elementIdMin = yamlInt("element_id_min", val); }
        else if (key == "element_id_max") { op.region.elementIdMax = yamlInt("element_id_max", val); }
    }
    // 파일 끝에서 끝난 블록도 chomping 을 적용한다(clip — 끝 빈 줄을 버린다)
    closeOffsetCard();
    if (!cardError.empty()) { console.error("[offset] " + cardError); return 1; }
    if (sawSourcePid && !pidBlock.seenKey.empty() && pidBlock.error.empty())
        pidBlock.error = "source_pid 와 " + pidBlock.seenKey + " 를 함께 줬다 — 하나만 적어라(여러 파트면 target_pids: [a, b])";
    if (!pidBlock.finish("offset", console)) return 1;   // 못 읽은 target_pid(s) · 두 키 함께 — rc 1
    if (!sawSourcePid) { op.sourcePid = pick.targetPid; op.sourcePids = pick.targetPids; }

    if (y.modelFile.empty()) { console.error("[offset] model not specified"); return 1; }
    // 카드 없이 돌면 층 PART 가 덱에 없는 MID 를 가리켜 LS-DYNA 가 죽는다 — 파싱이 실패하면 오류로 알린다
    if (sawMatCardsKey && op.materialCards.empty()) {
        console.error("[offset] material_cards 에 '- |' 블록 항목이 하나도 없습니다 / "
                      "material_cards has no '- |' block items.");
        return 1;
    }
    std::string modelPath = y.resolvePath(y.modelFile);
    if (rejectEmptyOutput(y, "offset", console)) return 1;
    std::string outputPrefix = y.getOutputPrefix();

    console.println("[offset] Model: " + modelPath);
    const auto ops = perPartLikeAssemble(AssemblyOperation::OFFSET, &AssemblyOperation::offset, op, "offset", console);
    if (ops.empty()) return 1;
    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    assembler.setDynainEmbed(y.dynainEmbed);       // `dynain_embed` — 초기응력을 덱 안에(assemble 과 같다 · 2026-12-03 모든 단독 op)
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    if (!applyPerPart(ops, "offset", assembler, console,
                      [&](const AssemblyOperation& o) { return assembler.applyOffset(o.offset, y.matE, y.matNu); })) return 1;
    if (!writeOutputChecked(assembler, outputPrefix, "offset", console)) return 1;
    console.println("[offset] Done -> " + outputPrefix + ".k");
    return 0;
}

// ── Standalone cad_solid_merge_to_deck ──────────────────────────────────────
// StepForge 조각(.k + 대응표 JSON)을 기존 덱에 넣는다 — 규칙과 검증은 `ModelAssembler::applyCadSolidMerge`.
// 산출 둘 — <output>.k(조각을 덱 번호로 옮겨 `*END` 앞에 넣은 덱) · <output>_fragment_map.json(같은 칸 집합의
// 대응표를 **덱 번호로** 옮긴 것 — 번호 이동을 되짚고, 뒤에 재결속·대조가 읽는다).
// ★요청 때 발행(2026-10-16 · 사용자 결정) — 번호 대역표를 두지 않는다. StepForge 조각을 요청할 때 대상 덱의 최대값 위
//   번호를 시작 번호로 주면(`export_part_fragment` 의 인자 이름 그대로) 조각이 덱 번호 그대로 들어온다 —
//   `cad_solid_merge_to_deck` 는 최대값 위에 있는 조각을 옮기지 않는다. 경계 문서의 `id_floor`(Q7 — 대응표의 `ranges` 를
//   읽어 대조한다)가 이 op 이다. 바닥은 assemble 과 같은 커서다 — 인클루드 닫힘까지 센다.
int runIdFloor(const std::string& yamlFile, ConsoleOutput& console) {
    const char* tag = "id_floor";
    {
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage(tag, tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, tag, console)) return 1;
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);
    std::string mapPath;
    std::vector<std::string> unknown;
    for (std::string ln; std::getline(f, ln);) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0] == '#') continue;
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        const std::string key = y.keyOf(tr, cp);
        const std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp + 1))));
        if (key == "model" || key == "output") y.parseCommonKey(key, val);
        else if (key == "fragment_map") mapPath = val;
        else unknown.push_back(key);
    }
    if (!unknown.empty()) {
        std::string ks;
        for (const auto& k : unknown) ks += (ks.empty() ? "" : ", ") + k;
        console.error(std::string("[") + tag + "] 모르는 키: " + ks + " — model · output · fragment_map(선택)만 받는다");
        return 1;
    }
    if (y.modelFile.empty() || y.outputFile.empty()) {
        console.error(std::string("[") + tag + "] model(조각을 넣을 덱)과 output(바닥 JSON)이 있어야 합니다");
        return 1;
    }
    const std::string modelPath = y.resolvePath(y.modelFile);
    std::string outPath = y.resolvePath(y.outputFile);
    if (outPath.size() < 5 || outPath.substr(outPath.size() - 5) != ".json") outPath += ".json";
    // ★쓰기 관문(2026-11-07 · output_guard) — 바닥 JSON 이 설정 · 모델 · 그 인클루드 · 대응표와 같은 파일이면 열기 전에 거절한다
    {
        auto reads = KooRemapper::output_guard::configAndModel(yamlFile, modelPath);
        if (!mapPath.empty()) reads.push_back({y.resolvePath(mapPath), "fragment_map"});
        if (KooRemapper::output_guard::refuse(tag, {outPath}, reads, console)) return 1;
    }

    ModelAssembler assembler;
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    const auto mx = assembler.idMaxima();
    // PID·SECID·MID 는 한 번호다(저쪽 라이터가 셋을 같은 번호로 쓴다 — 삽입도 한 이동량으로 옮긴다)
    const long long nodeStart = (long long)mx.node + 1, elemStart = (long long)mx.elem + 1;
    const long long pidStart = (long long)std::max({mx.part, mx.section, mx.material}) + 1;
    const long long sidStart = (long long)mx.set + 1;
    console.println(std::string("[") + tag + "] " + modelPath + " — 인클루드 닫힘까지 센 최대값 위");
    console.println("  node_start " + std::to_string(nodeStart) + " · elem_start " + std::to_string(elemStart) +
                    " · pid_start " + std::to_string(pidStart) + " · sid_start " + std::to_string(sidStart));
    // ★다음 번호가 LS-DYNA 정수 상한(2147483647 — Vol_I 19325)을 넘으면 내지 않는다(2026-11-21). 예전엔 요소 번호가 상한인 덱에
    //   `elem_start: 2147483648` 을 rc 0 으로 냈다 — 받는 쪽이 그 번호로 지으면 솔버가 못 읽는 덱이 된다
    {
        const std::pair<const char*, long long> starts[] = {
            {"node_start", nodeStart}, {"elem_start", elemStart}, {"pid_start", pidStart}, {"sid_start", sidStart}};
        for (const auto& [name, v] : starts) {
            if (v <= 2147483647LL) continue;
            console.error(std::string("[") + tag + "] " + name + " " + std::to_string(v) + " — LS-DYNA 정수 상한 2147483647 을 넘는다. "
                          "이 덱 위로는 번호를 더 낼 수 없다 — 덱의 번호를 낮춘 뒤 다시 돌린다");
            return 1;
        }
    }

    // 대응표를 주면 그 `ranges` 가 바닥 위인지 대조한다(Q7) — 위면 넣을 때 옮기지 않는다(대응표 번호 = 덱 번호)
    std::string checkJson;
    bool below = false;
    if (!mapPath.empty()) {
        mapPath = y.resolvePath(mapPath);
        std::ifstream mf(mapPath, std::ios::binary);
        if (!mf.is_open()) { console.error(std::string("[") + tag + "] 대응표를 열 수 없다: " + mapPath); return 1; }
        std::stringstream ss;
        ss << mf.rdbuf();
        std::string mapText = ss.str();
        if (KooRemapper::json::stripBom(mapText))   // 윈도우 편집기의 BOM — 떼고 읽는다(2026-12-03 · B12)
            console.warning(std::string("[") + tag + "] 대응표 " + KooRemapper::json::bomWarning(mapPath));
        KooRemapper::fragment::Map m;
        std::string err;
        if (!KooRemapper::fragment::parseMap(mapText, m, err)) {
            console.error(std::string("[") + tag + "] 대응표 — " + err);
            return 1;
        }
        std::string rows;
        auto one = [&](const char* name, const KooRemapper::fragment::Range& r, long long start) {
            std::string verdict = "unused";
            if (r.used) {
                verdict = r.lo >= start ? "above" : "below";
                if (r.lo < start) below = true;
                console.println(std::string("  ") + name + " " + std::to_string(r.lo) + "~" + std::to_string(r.hi) +
                                (r.lo >= start ? " — 바닥 위(옮기지 않는다)" : " — 바닥 아래에 걸친다(넣을 때 옮긴다)"));
            }
            rows += std::string(rows.empty() ? "" : ", ") + "\"" + name + "\": \"" + verdict + "\"";
        };
        one("node", m.node, nodeStart);
        one("elem", m.elem, elemStart);
        one("pid", m.pid, pidStart);
        one("sid", m.sid, sidStart);
        checkJson = ",\n  \"check\": {\"fragment_map\": " + KooRemapper::json::quote(mapPath) + ", " + rows + "}";
    }
    {
        std::ofstream o(outPath, std::ios::binary);
        if (!o.is_open()) { console.error(std::string("[") + tag + "] 쓸 수 없다: " + outPath); return 1; }
        o << "{\n  \"deck\": " << KooRemapper::json::quote(modelPath) << ",\n"
          << "  \"basis\": \"인클루드 닫힘까지 센 최대값 + 1. 이름은 StepForge export_part_fragment 의 시작 번호 인자 그대로. "
             "pid_start 는 PID·SECID·MID 셋의 최대값 위(조각은 셋을 같은 번호로 쓴다)\",\n"
          << "  \"node_start\": " << nodeStart << ",\n  \"elem_start\": " << elemStart << ",\n"
          << "  \"pid_start\": " << pidStart << ",\n  \"sid_start\": " << sidStart << checkJson << "\n}\n";
        if (std::string why; !KooRemapper::deck_write::finish(o, outPath, &why)) {   // 디스크가 차면 잘린 파일을 rc 0 으로 냈다(L-18)
            console.error("JSON 쓰기가 멈췄다: " + why);
            return 1;
        }
    }
    console.println(std::string("[") + tag + "] -> " + outPath);
    if (below) {
        console.error(std::string("[") + tag + "] 대응표의 번호가 이 덱의 바닥 아래에 걸친다 — 이 바닥으로 발행한 조각이 아니다");
        return 1;
    }
    return 0;
}

int runRebindAfterRemesh(const std::string& yamlFile, ConsoleOutput& console) {
    const char* tag = "rebind_entities_after_remesh";
    {   // 탭 들여쓰기는 파싱 전에 거른다(다른 단독 op 과 같다)
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage(tag, tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, tag, console)) return 1;
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);

    KooRemapper::rebind::Input in;
    std::string output;
    std::vector<std::string> unknown;
    for (std::string ln; std::getline(f, ln);) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0] == '#') continue;
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        const std::string key = y.keyOf(tr, cp);
        const std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp + 1))));
        if      (key == "old_deck")   in.oldDeck = val;
        else if (key == "new_deck")   in.newDeck = val;
        else if (key == "entities")   in.entities = val;
        else if (key == "output")     output = val;
        else if (key == "range_diff") in.rangeDiff = val;
        else if (key == "tolerance") {
            // 공차는 **줄 때만**(사용자 결정 2026-10-17) — 숫자가 아니거나 음수면 거절한다(조용히 0 으로 읽지 않는다)
            char* end = nullptr;
            const double t = std::strtod(val.c_str(), &end);
            if (val.empty() || end == val.c_str() || *end != '\0' || !(t >= 0) || !std::isfinite(t)) {
                console.error(std::string("[") + tag + "] tolerance 는 0 이상의 수여야 합니다: " + val);
                return 1;
            }
            in.tolerance = t;
        }
        else unknown.push_back(key);
    }
    // 모르는 키는 거절한다 — `model:` 을 적으면 조용히 무시되어 다른 덱을 기준으로 삼을 수 있다
    if (!unknown.empty()) {
        std::string ks;
        for (const auto& k : unknown) ks += (ks.empty() ? "" : ", ") + k;
        console.error(std::string("[") + tag + "] 모르는 키: " + ks +
                      " — old_deck · new_deck · entities · output · range_diff(선택) · tolerance(선택)만 받는다");
        return 1;
    }
    if (in.oldDeck.empty() || in.newDeck.empty() || in.entities.empty() || output.empty()) {
        console.error(std::string("[") + tag + "] old_deck(블록이 가리키던 덱) · new_deck(다시 구운 덱) · "
                      "entities(덧붙인 블록) · output 이 모두 있어야 합니다");
        return 1;
    }
    in.oldDeck = y.resolvePath(in.oldDeck);
    in.newDeck = y.resolvePath(in.newDeck);
    in.entities = y.resolvePath(in.entities);
    in.output = y.resolvePath(output);
    if (!in.rangeDiff.empty()) in.rangeDiff = y.resolvePath(in.rangeDiff);
    // ★쓰기 관문(2026-11-07 · output_guard) — 예전엔 output 과 entities 를 **문자열로만** 견줘 `./x` · 절대 경로 · 링크 · 두 덱과
    //   그 인클루드 · range_diff · 설정은 보지 않았다. 같은 파일이면 열기 전에 거절한다(원본을 덮어쓰지 않는다)
    {
        std::vector<KooRemapper::output_guard::Input> reads{{yamlFile, "설정 YAML"}};
        for (auto& r : KooRemapper::output_guard::modelInputs(in.oldDeck, "old_deck")) reads.push_back(std::move(r));
        for (auto& r : KooRemapper::output_guard::modelInputs(in.newDeck, "new_deck")) reads.push_back(std::move(r));
        reads.push_back({in.entities, "entities"});
        if (!in.rangeDiff.empty()) reads.push_back({in.rangeDiff, "range_diff"});
        if (KooRemapper::output_guard::refuse(tag, {in.output}, reads, console)) return 1;
    }
    console.println(std::string("[") + tag + "] old " + in.oldDeck + " → new " + in.newDeck);
    console.println(std::string("[") + tag + "] entities " + in.entities +
                    (in.rangeDiff.empty() ? "" : "  (range_diff " + in.rangeDiff + ")"));
    return KooRemapper::rebind::run(in, console);
}

int runCadSolidMerge(const std::string& yamlFile, ConsoleOutput& console) {
    const char* tag = "cad_solid_merge_to_deck";
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage(tag, tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, tag, console)) return 1;

    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);

    CadSolidMergeOperation op;
    // 모르는 키는 거절한다 — 형제 op(id_floor · 재결속)과 같다. `deck_units:` 같은 오타를 조용히 넘기면 기본 단위로 넣게 된다
    std::vector<std::string> unknown;
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0] == '#') continue;
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = y.keyOf(tr, cp);
        std::string val = y.stripQuotes(y.trim(KooRemapper::yamlStripComment(tr.substr(cp + 1))));
        if (key == "model" || key == "base_model" || key == "output") y.parseCommonKey(key, val);
        else if (key == "fragment")     op.fragment = val;
        else if (key == "fragment_map") op.fragmentMap = val;
        else if (key == "deck_unit")    op.deckUnit = val;
        else unknown.push_back(key);
    }
    f.close();
    if (!unknown.empty()) {
        std::string ks;
        for (const auto& k : unknown) ks += (ks.empty() ? "" : ", ") + k;
        console.error(std::string("[") + tag + "] 모르는 키: " + ks +
                      " — model · output · fragment · fragment_map · deck_unit(선택)만 받는다");
        return 1;
    }

    if (y.modelFile.empty()) { console.error(std::string("[") + tag + "] model 이 없습니다 — 조각을 넣을 덱"); return 1; }
    if (op.fragment.empty() || op.fragmentMap.empty()) {
        console.error(std::string("[") + tag + "] fragment(조각 .k)와 fragment_map(대응표 JSON)이 둘 다 있어야 합니다");
        return 1;
    }
    if (rejectEmptyOutput(y, tag, console)) return 1;
    const std::string modelPath = y.resolvePath(y.modelFile);
    op.fragment = y.resolvePath(op.fragment);
    op.fragmentMap = y.resolvePath(op.fragmentMap);
    const std::string outputPrefix = y.getOutputPrefix();

    console.println(std::string("[") + tag + "] Model   : " + modelPath);
    console.println(std::string("[") + tag + "] Fragment: " + op.fragment + "  (map " + op.fragmentMap + ")");
    const std::string mapOut = outputPrefix + "_fragment_map.json";
    ModelAssembler assembler;
    assembler.planWrite(mapOut);   // 덱 뒤에 쓰는 대응표도 쓰기 관문이 덱보다 먼저 견준다(2026-11-07)
    assembler.setFlattenIncludes(y.flattenIncludes);   // `flatten_includes` — 로드 전에
    if (!y.flattenBad.empty()) console.warning("flatten_includes 값 「" + y.flattenBad + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)");
    if (!y.dynainBad.empty()) { console.error("dynain_embed 값 「" + y.dynainBad + "」 을 참·거짓으로 읽지 못했다 — true 또는 false 로 주라(assemble 과 같다)"); return 1; }
    if (!assembler.loadBaseModel(modelPath)) { console.error(assembler.getErrorMessage()); return 1; }
    if (!assembler.applyCadSolidMerge(op)) { console.error(assembler.getErrorMessage()); return 1; }
    for (const auto& msg : assembler.infoMessages) console.println(msg);
    if (!writeOutputChecked(assembler, outputPrefix, tag, console)) return 1;

    {
        std::ofstream mo(mapOut, std::ios::binary);
        if (!mo.is_open()) { console.error(std::string("[") + tag + "] 옮긴 대응표를 쓰지 못했다: " + mapOut); return 1; }
        mo << KooRemapper::fragment::toJson(assembler.mergedMaps().front()) << "\n";
        if (std::string why; !KooRemapper::deck_write::finish(mo, mapOut, &why)) {   // 디스크가 차면 잘린 파일을 rc 0 으로 냈다(L-18)
            console.error("대응표 쓰기가 멈췄다: " + why);
            return 1;
        }
    }
    console.println(std::string("[") + tag + "] Done -> " + outputPrefix + ".k · " + mapOut);
    return 0;
}

// 계획이 가리키는 동반 파일 이름 — `files` 의 키와 줄이 가리킨 이름(field.file · field.new_section.file · fragment.file · instead.file).
// 계획 폴더 바로 아래의 맨 이름만(경로 · `..` 은 적용 쪽이 거절한다). 읽지 못하는 계획(열 수 없다 · JSON 이 아니다 — 깨진 끝 · BOM ·
// 객체가 아니다 · `files` 객체가 없다)이면 false — 동반 파일을 **모른다**. 그 계획은 어차피 거절되지만 거절 보고는 쓰므로, 부르는 쪽이
// 계획 폴더의 파일을 다 입력으로 본다(`carryoverFolderFiles` · 적대적 검토 11-08 #1 — 예전엔 빈 목록이라 `report: field_2.bin` 이
// rc 1 plan_json 으로 거절하며 field_2.bin 을 보고로 덮었다)
static bool carryoverCompanionNames(const std::string& planPath, std::vector<std::string>& out) {
    std::ifstream f(planPath, std::ios::binary);
    if (!f.is_open()) return false;
    std::ostringstream ss;
    ss << f.rdbuf();
    KooRemapper::json::Value v;
    std::string err;
    if (!KooRemapper::json::parse(ss.str(), v, err) || v.type != KooRemapper::json::Value::Type::Object) return false;
    using VT = KooRemapper::json::Value::Type;
    if (const auto* fs = v.get("files"); !fs || fs->type != VT::Object) return false;   // 동반 파일의 표(판 1 · 2 의 필수 칸)가 없다
    auto add = [&](const KooRemapper::json::Value* s) {
        if (!s || s->type != VT::String || s->s.empty() || s->s == "." || s->s == "..") return;
        if (s->s.find_first_of("/\\:") != std::string::npos || s->s.find('\0') != std::string::npos) return;
        out.push_back(s->s);
    };
    if (const auto* fs = v.get("files"); fs && fs->type == VT::Object)
        for (const auto& kv : fs->obj) {
            KooRemapper::json::Value name;
            name.type = VT::String;
            name.s = kv.first;
            add(&name);
        }
    for (const char* list : {"parts", "added"})
        if (const auto* a = v.get(list); a && a->type == VT::Array)
            for (const auto& row : a->arr) {
                if (row.type != VT::Object) continue;
                for (const char* k : {"fragment", "instead"})
                    if (const auto* x = row.get(k); x && x->type == VT::Object) add(x->get("file"));
                if (const auto* fld = row.get("field"); fld && fld->type == VT::Object) {
                    add(fld->get("file"));
                    if (const auto* ns = fld->get("new_section"); ns && ns->type == VT::Object) add(ns->get("file"));
                }
            }
    return true;
}

// 앞 실행의 이월 보고인가 — 우리 보고는 `{` 다음 첫 칸이 `"format": "dynaforge-carryover-apply"` 다(`carryover::toJson`). 앞의 BOM ·
// 공백 · 줄 끝(CRLF)은 건너뛰고 본다. 동반 파일을 모를 때 이 파일만은 계획 폴더에 있어도 다시 쓴다(같은 report 로 다시 돌릴 수 있게)
static bool isCarryoverReport(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f.is_open()) return false;
    char buf[256];
    f.read(buf, sizeof buf);
    const std::string s(buf, static_cast<size_t>(f.gcount()));
    size_t i = s.rfind("\xEF\xBB\xBF", 0) == 0 ? 3 : 0;
    auto token = [&](const std::string& t) {
        while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\r' || s[i] == '\n')) ++i;
        if (s.compare(i, t.size(), t) != 0) return false;
        i += t.size();
        return true;
    };
    return token("{") && token("\"format\"") && token(":") && token("\"dynaforge-carryover-apply\"");
}

// 계획 폴더의 파일(링크면 가리키는 것이 파일인 것) — 동반 파일을 모를 때 다 입력으로 본다. 앞 실행의 보고만 뺀다. 폴더는 건너뛴다
static std::vector<std::string> carryoverFolderFiles(const std::string& planPath) {
    std::vector<std::string> out;
    std::filesystem::path dir = std::filesystem::path(planPath).parent_path();
    if (dir.empty()) dir = ".";
    std::error_code ec;
    for (std::filesystem::directory_iterator it(dir, ec), end; !ec && it != end; it.increment(ec)) {
        std::error_code fe;
        if (!it->is_regular_file(fe)) continue;
        const std::string p = it->path().string();
        if (!isCarryoverReport(p)) out.push_back(p);
    }
    return out;
}

// ── Standalone apply_carryover_plan ─────────────────────────────────────────
// StepForge 이월 계획(plan.json · field_<PID>.bin · fragment_<PID>.k)을 덱에 적용한다 — 규칙과 검사는
// `ModelAssembler::applyCarryoverPlan` · 쓴 덱 대조와 품질 관문은 `verifyCarryoverOutput`.
// 산출 둘 — <output>.k(고친 덱) · 보고 JSON(`report`, 기본 <output 줄기>_carryover.json). 보고는 **거절해도** 쓴다
// (걸린 것 전부 · 처리마다 결과 — 저쪽이 그것을 읽고 계획을 고친다). 거절이면 덱을 쓰지 않는다(rc 1).
// ★쓰기는 임시 파일 + 바꿔 넣기(사용자 결정 11-07 밤 — extract-parts 와 같은 규칙) — 거절 · 실패면 output 자리의 앞 파일은 그대로다.
int runApplyCarryoverPlan(const std::string& yamlFile, ConsoleOutput& console) {
    const char* tag = "apply_carryover_plan";
    {
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage(tag, tabLine));
            return 1;
        }
    }
    StandaloneYamlBase y;
    y.resolveFiles(yamlFile);
    if (rejectMultiOperation(yamlFile, tag, console)) return 1;
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);
    std::string planFile, reportFile;
    std::vector<std::string> unknown;
    // 옵트인 셋(DF-RL2 · 2026-12-19 — 계약 §6 · 사용자 결정 12-12 묻는 것 2 · 7). 없으면 11-07 그대로(거절). 값이 둘 밖이거나 빈 값(`key:` · null)이면 rc 1
    KooRemapper::carryover::Options opt;
    std::string optError;
    for (std::string ln; std::getline(f, ln);) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string tr = y.trim(ln);
        if (tr.empty() || tr[0] == '#') continue;
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        const std::string key = y.keyOf(tr, cp);
        const std::string raw = y.trim(KooRemapper::yamlStripComment(tr.substr(cp + 1)));
        const std::string val = y.stripQuotes(raw);
        if (key == "model" || key == "output") y.parseCommonKey(key, val);
        else if (key == "plan") planFile = val;
        else if (key == "report") reportFile = val;
        else if (key == "rebind" || key == "shared_nodes") {
            const std::string v = KooRemapper::yamlDecodeQuotedScalar(raw);
            const char* other = key == "rebind" ? "geometric" : "follow";
            if (v == "refuse" || v == other) (key == "rebind" ? opt.geometric : opt.follow) = (v == other);
            else if (optError.empty())
                optError = key + " 은 refuse · " + other + " 가운데 하나다 — '" + raw + "'(빈 값 · null 은 받지 않는다 — 기본 refuse 면 키째 뺀다)";
        } else if (key == "new_part_contacts" || key == "new_part_velocity") {
            const std::string v = KooRemapper::yamlDecodeQuotedScalar(raw);
            if (v == "report" || v == "inherit") (key == "new_part_contacts" ? opt.inherit : opt.velocity) = v == "inherit";
            else if (optError.empty())
                optError = key + " 는 report · inherit 가운데 하나다 — '" + raw + "'(빈 값 · null 은 받지 않는다 — 기본 report 면 키째 뺀다)";
        } else if (key == "rebind_tol") {
            try {
                opt.tol = KooRemapper::yamlReal(key, raw);
                opt.hasTol = true;
                if (!(opt.tol > 0) && optError.empty())
                    optError = "rebind_tol 은 0 보다 큰 배수다(두 기본 허용 거리에 같이 곱한다 — mm 가 아니다) — '" + raw + "'";
            } catch (const KooRemapper::YamlNumberError& e) {
                if (optError.empty()) optError = e.what();
            }
        } else unknown.push_back(key);
    }
    f.close();
    // 모르는 키는 거절한다 — 형제 op(cad_solid_merge_to_deck · id_floor)과 같다
    if (!unknown.empty()) {
        std::string ks;
        for (const auto& k : unknown) ks += (ks.empty() ? "" : ", ") + k;
        console.error(std::string("[") + tag + "] 모르는 키: " + ks + " — model · plan · output · report(선택) · rebind · rebind_tol · shared_nodes · new_part_contacts · new_part_velocity(선택)만 받는다");
        return 1;
    }
    if (!optError.empty()) {
        console.error(std::string("[") + tag + "] " + optError);
        return 1;
    }
    if (opt.hasTol && !opt.geometric) {   // 덮을 허용 거리가 없다 — 말없이 버리지 않는다
        console.error(std::string("[") + tag + "] rebind_tol 은 rebind: geometric 과 함께만 받는다(refuse 는 거리를 재지 않는다 — 덮을 허용 거리가 없다)");
        return 1;
    }
    if (y.modelFile.empty() || planFile.empty()) {
        console.error(std::string("[") + tag + "] model(고칠 덱)과 plan(StepForge plan.json)이 있어야 합니다");
        return 1;
    }
    if (rejectEmptyOutput(y, tag, console)) return 1;
    const std::string modelPath = y.resolvePath(y.modelFile);
    const std::string planPath = y.resolvePath(planFile);
    const std::string outputPrefix = y.getOutputPrefix();
    const std::string outPath = outputPrefix + ".k";
    const std::string reportPath = reportFile.empty() ? outputPrefix + "_carryover.json" : y.resolvePath(reportFile);
    // ★이 op 이 읽는 파일 — 주 덱 · 인클루드 닫힘 · 계획 · 계획의 동반 파일(files 와 줄이 가리킨 이름 — 변위장 · 조각 · 새 셸 섹션) ·
    //   설정 YAML(`resolveFiles` 가 적어 두어 관문이 저절로 본다). 산출 · 보고는 그 어느 것과도 같으면 안 된다(공용 관문 `output_guard` —
    //   정규 경로 · 심볼릭 · 하드 링크). 판 2 는 인클루드를 읽기만 하고(사용자 결정 11-07), 동반 파일을 덮으면 계획을 다시 받아야 한다
    //   (2026-11-07 적대적 검토 #3). 설정 YAML 은 예전 대조에 빠져 `report: a.yaml` 이 설정을 보고로 덮었고(rc 0) · 설정과 같은 output 은
    //   쓰기 관문에 걸린 뒤 「옛 산출」로 지워졌다(11-07 밤 실측)
    std::vector<KooRemapper::output_guard::Input> reads = KooRemapper::output_guard::modelInputs(modelPath);
    reads.push_back({planPath, "plan"});
    std::vector<std::string> companions;
    const bool companionsKnown = carryoverCompanionNames(planPath, companions);
    for (const auto& n : companions)
        reads.push_back({(std::filesystem::path(planPath).parent_path() / n).string(), "계획의 동반 파일"});   // 적용 쪽과 같은 자리
    // 계획을 읽지 못하면 동반 파일을 모른다 — 계획 폴더의 파일을 다 입력으로 본다(앞 실행의 보고는 뺀다 · 적대적 검토 11-08 #1)
    if (!companionsKnown)
        for (auto& p : carryoverFolderFiles(planPath))
            reads.push_back({std::move(p), "계획 폴더의 파일 — 계획을 읽지 못해 동반 파일을 모른다"});
    auto isDir = [](const std::string& p) {
        std::error_code ec;
        return std::filesystem::is_directory(p, ec);
    };
    std::string why;
    // 쓰기가 실제로 닿을 자리도 견준다 — 링크(매달린 것도)를 커널처럼 물리로 따라간 자리(여섯째 검토 S3 — 매달린 링크의 `..` 를 낱말로
    // 풀어 계획 · 주 덱을 덮었다). 준 경로와 따로 견준다(제 물리 자리와 견주면 늘 같다)
    const std::string reportPhys = KooRemapper::staged_write::physicalTarget(reportPath);
    const std::string outPhys = KooRemapper::staged_write::physicalTarget(outPath);
    // 보고 자리가 입력 · 산출 · 폴더면 보고조차 쓸 자리가 없다 — 콘솔로만 거절한다(아무것도 쓰지 않는다)
    if (KooRemapper::output_guard::findClash({reportPath}, reads, why) || KooRemapper::output_guard::findClash({reportPhys}, reads, why) ||
        KooRemapper::include_closure::sameFile(reportPath, outPath) || KooRemapper::include_closure::sameFile(reportPhys, outPhys) ||
        isDir(reportPath)) {
        if (why.empty()) why = isDir(reportPath) ? "report 「" + reportPath + "」 자리가 폴더다" : "report 「" + reportPath + "」 가 output 과 같다";
        console.error(std::string("[") + tag + "] " + why + " — 보고를 쓸 자리가 없어 아무것도 쓰지 않았다. report 를 다른 이름으로 주라");
        return 1;
    }
    // 산출 자리가 입력 · 폴더면 보고(안전한 자리)에 적고 거절한다 — 아무것도 쓰거나 지우지 않는다
    std::string outClobber;
    if (KooRemapper::output_guard::findClash({outPath}, reads, why) || KooRemapper::output_guard::findClash({outPhys}, reads, why))
        outClobber = "output — " + why + "(계획이 지문으로 고정한 입력 · 설정은 덮어쓰지 않는다) · output 을 다른 이름으로 주라";
    else if (isDir(outPath))
        outClobber = "output 「" + outPath + "」 자리가 폴더다 — 폴더는 덮거나 지우지 않는다 · output 을 다른 이름으로 주라";
    console.println(std::string("[") + tag + "] Model : " + modelPath);
    console.println(std::string("[") + tag + "] Plan  : " + planPath);

    // ★쓰기는 같은 폴더의 임시 파일(`.<이름>.kr_tmp_…`)에 하고 대조 · 품질 관문까지 지나면 바꿔 넣는다(extract-parts 와 같은 규칙 —
    //   사용자 결정 11-07 밤). 거절 · 실패면 이번 실행의 임시 파일만 지운다 — output 자리의 앞 파일 · 폴더 · 남의 파일은 건드리지 않는다
    //   (예전엔 거절하면 앞 실행의 덱을 「옛 산출」로 지웠다 — 플랫폼에서 앞 잡의 출력이 사라졌다 · `stale_output_removed`)
    KooRemapper::staged_write::StagedFiles staged;
    KooRemapper::carryover::Report rep;
    rep.policy = opt;
    // 도우미가 남긴 말(읽기 전용 폴더의 제자리 쓰기 · 이름 바꾸기 대신 제자리로 쓴 것 — 원자적이 아니다)을 찍는다
    auto stagedNotes = [&]() {
        for (const auto& n : staged.takeNotes())
            n.warn ? console.warning(std::string("[") + tag + "] " + n.text) : console.println(std::string("[") + tag + "] " + n.text);
    };
    // 보고 · 콘솔에 실릴 글의 임시 이름을 제 이름으로 — 쓰기 관문의 말(long 덱은 접미사 없는 접두)과 되읽기 예외가 임시 경로를
    // 실었다(3차 검토 · 판 2 검토). 보고의 글 칸 전부(problems · warnings 의 detail · added 의 why)
    auto unstageReport = [&]() {
        for (auto* v : {&rep.problems, &rep.warnings})
            for (auto& p : *v) p.detail = staged.unstage(p.detail);
        for (auto& a : rep.added) a.why = staged.unstage(a.why);
    };
    auto writeReport = [&]() {
        std::string why;
        unstageReport();
        if (!staged.writeText(reportPath, KooRemapper::carryover::toJson(rep), why) || !staged.commit(reportPath, why)) {
            console.error(std::string("[") + tag + "] 보고를 쓸 수 없다: " + reportPath + " (" + why + ")");
            return false;
        }
        stagedNotes();
        console.println(std::string("[") + tag + "] Report: " + reportPath);
        return true;
    };
    auto printList = [&](const std::vector<KooRemapper::carryover::Problem>& v, bool problems) {
        for (const auto& p : v) {
            const std::string line = (p.pid > 0 ? "[PID " + std::to_string(p.pid) + "] " : std::string()) + p.kind + " — " + p.detail;
            if (problems) console.error(staged.unstage(line));
            else console.warning(staged.unstage(line));
        }
    };
    // 거절 · 실패 — 이번 실행의 임시 파일만 지우고 보고(ok false · output_written false · 걸린 것 전부)를 쓴다. output 자리의 앞 파일은
    // 그대로다 — 보고의 output_written 이 그것이 이번 산출이 아니라고 말한다(제자리로 옮겨 쓰다 멈춘 때만 빼고 — 그 파일은 잘렸다 ·
    // problems 의 output_damaged)
    // 바꿔 넣는 동안 쥐는 잠금 — 거절 보고를 쓸 때도 쥔다(아직 안 쥐었으면 그때만 · 여섯째 검토 — 예전엔 잠금 없이 썼다)
    std::unique_ptr<KooRemapper::staged_write::CommitLock> commitHeld;
    auto refuse = [&](const std::string& why) {
        rep.ok = false;
        rep.outputWritten = false;
        rep.deckShaOut.clear();
        for (auto& ar : rep.added) {   // 덱을 쓰지 않았으면 물려받은 접촉도 없다 — 물려받을 수 있는 것으로 되돌린다(새 번호는 쓰이지 않았다)
            for (auto& e : ar.contacts.inherited) {
                e.hasTo = false;
                e.newSet = 0;
                ar.contacts.inheritable.push_back(e);
            }
            ar.contacts.inherited.clear();
        }
        staged.discardAll();
        printList(rep.problems, true);
        printList(rep.warnings, false);
        std::unique_ptr<KooRemapper::staged_write::CommitLock> mine;
        if (!commitHeld) {   // output 폴더가 없거나 쓸 수 없으면 말없이(거기 바꿔 넣을 것이 없다 · 마지막 검토)
            mine = std::make_unique<KooRemapper::staged_write::CommitLock>(outPath, 30.0, true);
            for (const auto& n : mine->takeNotes()) console.warning(std::string("[") + tag + "] " + n.text);
        }
        writeReport();
        stagedNotes();   // 임시 파일을 못 지웠으면 그 말도(여섯째 검토 S11)
        console.error(std::string("[") + tag + "] " + why);
        return 1;
    };
    auto unapply = [&]() {
        for (auto& pr : rep.parts) if (pr.result == "applied") pr.result = "skipped";
        for (auto& ar : rep.added) if (ar.result == "applied") ar.result = "skipped";
    };

    // 계획을 읽지 못하면(열 수 없다 · JSON 이 아니다 · 객체가 아니다 · files 표가 없다) 덱은 쓰지 않는다 — 산출 자리(위 outClobber)는 보지
    // 않고 계획의 문제(plan_read · plan_json · plan_schema — 적용 쪽과 같은 읽기)만 보고에 적고 거절한다(보고 자리는 위에서 보았다 · 보고 말고는
    // 아무것도 쓰지 않는다). 예전엔 산출 자리를 먼저 보아, 앞 실행이 계획 폴더에 남긴 산출이 「동반 파일을 모르는 폴더의 파일」 로 걸려 깨진
    // 계획을 다시 돌리면 output_clobber 만 말했다(적대적 검토 11-08 S7 — 고칠 것은 계획인데 보고는 output 을 바꾸라고 했다)
    if (!companionsKnown) {
        std::ifstream pf(planPath, std::ios::binary);
        if (!pf.is_open()) {
            rep.problems.push_back({0, "plan_read", "계획을 열지 못했다: " + planPath});
        } else {
            std::ostringstream ps;
            ps << pf.rdbuf();
            rep.planRead = true;
            rep.planSha256 = KooRemapper::util::sha256Hex(ps.str());
            KooRemapper::carryover::Plan plan;
            KooRemapper::carryover::parsePlan(ps.str(), plan, rep.problems);
        }
        if (rep.problems.empty()) rep.problems.push_back({0, "plan_schema", "계획의 동반 파일 표(files 객체)를 읽지 못했다"});
        return refuse("계획을 읽지 못했다 — 덱을 쓰지 않았다(보고만 남긴다)");
    }
    if (!outClobber.empty()) {
        rep.problems.push_back({0, "output_clobber", outClobber});
        return refuse("output 자리에 쓸 수 없다 — 아무것도 쓰지 않았다(보고만 남긴다)");
    }
    // 앞 실행이 끝나지 못하고(SIGKILL · 시간 초과) 남긴 덱 · 보고의 임시 파일 — 주인 프로세스가 없는 것만 지운다(공용 staged_write)
    {
        std::vector<KooRemapper::staged_write::Note> notes;
        for (const std::string& p : {outPath, reportPath}) KooRemapper::staged_write::sweepStale(p, &notes);
        for (const auto& n : notes) n.warn ? console.warning(std::string("[") + tag + "] " + n.text) : console.println(std::string("[") + tag + "] " + n.text);
    }

    // 이 op 안의 어떤 예외도 보고를 남기고 덱을 바꿔 넣지 않는다(리뷰 11-07 — map::at 이 보고 없이 rc 1 로 끝났다)
    std::string internal;
    try {
        ModelAssembler assembler;
        if (!assembler.loadBaseModel(modelPath, true)) {   // 겹친 요소 번호는 사전 검사가 자리까지 말한다(eid_collision)
            rep.problems.push_back({0, "deck_read", assembler.getErrorMessage()});
            return refuse("덱을 읽지 못했다 — 덱을 쓰지 않았다");
        }
        if (!assembler.applyCarryoverPlan(planPath, outPath, rep, opt))
            return refuse("사전 검사에서 " + std::to_string(rep.problems.size()) + " 건이 걸렸다 — 계획 전체를 적용하지 않았고 덱을 쓰지 않았다");
        for (const auto& msg : assembler.infoMessages) console.println(msg);
        // 덱은 output 옆의 임시 파일에 쓴다(쓰기는 <접두>.k 를 쓴다). 쓰기 관문이 남긴 말의 임시 이름은 output 이름으로 바꿔 싣는다.
        // 링크면 따라간 파일 옆 · 읽기 전용 폴더의 쓸 수 있는 파일이면 시스템 임시 폴더에(바꿔 넣을 때 제자리로) · 장치 · FIFO 면 그 자리에
        // 바로(공용 staged_write — 배포 판이 제자리로 쓰던 꼴들)
        std::string tmpDeck, stageWhy;
        if (!staged.reserve(outPath, ".k", tmpDeck, stageWhy)) {
            rep.problems.push_back({0, "write", "output 자리(" + outPath + ")에 쓸 수 없다(" + stageWhy + ")"});
            unapply();
            return refuse("덱 쓰기가 멈췄다 — 산출이 없다(output 자리의 앞 파일은 그대로다)");
        }
        stagedNotes();
        const auto unstaged = [&](const std::string& s) { return staged.unstage(s); };
        if (!writeOutputChecked(assembler, tmpDeck.substr(0, tmpDeck.size() - 2), tag, console, unstaged)) {
            const std::string msg = assembler.getErrorMessage().empty() ? std::string("쓰기 관문에서 멈췄다") : assembler.getErrorMessage();
            rep.problems.push_back({0, "write", staged.unstage(msg)});
            unapply();
            return refuse("덱 쓰기가 멈췄다 — 산출이 없다(output 자리의 앞 파일은 그대로다)");
        }
        if (!assembler.verifyCarryoverOutput(tmpDeck, rep, outPath))   // 인클루드 이름은 덱이 놓일 자리에서 푼다(11-08 S6)
            return refuse("쓴 덱의 대조 · 품질 관문에서 걸렸다 — 바꿔 넣지 않았다(output 자리의 앞 파일은 그대로다): " + outPath);
        {
            std::ifstream o(tmpDeck, std::ios::binary);
            std::ostringstream ss;
            ss << o.rdbuf();
            rep.deckShaOut = KooRemapper::util::sha256Hex(ss.str());
        }
        rep.ok = true;
        rep.outputWritten = true;
        unstageReport();
        printList(rep.warnings, false);
        // 보고를 먼저 임시로 써 두고 잠금을 쥐고 덱 · 보고 차례로 바꿔 넣는다 — 덱을 바꿔 넣지 못하면 앞 파일 그대로 거절한다.
        // ★보고는 늘 마지막이다. 잠금(.kr_tmp_lock_<이름 해시> · flock)은 같은 output 을 쓰는 동시 실행이 덱과 보고를 섞지 못하게 한다
        if (!staged.writeText(reportPath, KooRemapper::carryover::toJson(rep), stageWhy)) {
            rep.problems.push_back({0, "write", "보고를 임시 파일에 쓰지 못했다: " + reportPath + " (" + stageWhy + ")"});
            unapply();
            return refuse("보고를 쓸 수 없다 — 덱을 바꿔 넣지 않았다(output 자리의 앞 파일은 그대로다)");
        }
        stagedNotes();
        commitHeld = std::make_unique<KooRemapper::staged_write::CommitLock>(outPath);
        for (const auto& n : commitHeld->takeNotes()) console.warning(std::string("[") + tag + "] " + n.text);
        if (!staged.commit(outPath, stageWhy)) {
            // 제자리로 옮겨 쓰다 멈췄으면 output 자리의 파일은 잘렸다 — 「앞 파일은 그대로다」 라고 말하지 않는다(여섯째 검토)
            const bool damaged = staged.damaged(outPath);
            rep.problems.push_back({0, damaged ? "output_damaged" : "write",
                                    "쓴 덱을 output 자리(" + outPath + ")로 바꿔 넣지 못했다(" + stageWhy + ")" +
                                        (damaged ? " — 쓰지 말고 다시 돌려라" : "")});
            unapply();
            return refuse(damaged ? "덱을 output 자리에 옮겨 쓰다 멈췄다 — 그 파일은 잘려 반쯤 쓴 채다(앞 덱도 이번 덱도 아니다 · 쓰지 말고 다시 돌려라)"
                                  : "덱을 바꿔 넣지 못했다 — output 자리의 앞 파일은 그대로다");
        }
        stagedNotes();
        // 덱은 이미 바꿔 넣었다 — 보고 없이 성공이라 말하지 않는다. 이름 바꾸기를 폴더 권한이 막으면 도우미가 그 파일에 제자리로 쓴다([WARN])
        if (!staged.commit(reportPath, stageWhy)) {
            console.error(std::string("[") + tag + "] 덱은 바꿔 넣었지만(" + outPath + ") 보고를 바꿔 넣지 못했다: " + reportPath + " (" + stageWhy +
                          ") — " + (staged.damaged(reportPath) ? "그 자리의 보고는 잘렸다(읽지 마라)" : "그 자리의 보고(있으면)는 이번 실행의 것이 아니다"));
            return 1;
        }
        stagedNotes();
        console.println(std::string("[") + tag + "] Report: " + reportPath);
        console.println(std::string("[") + tag + "] Done -> " + outPath + "  (sha256 " + rep.deckShaOut + ")");
        return 0;
    } catch (const std::exception& e) {
        internal = e.what();
    } catch (...) {
        internal = "알 수 없는 예외";
    }
    rep.problems.push_back({0, "internal_error", "이월 적용 안에서 예외가 났다(" + internal + ") — 덱을 바꿔 넣지 않았다(output 자리의 앞 파일은 "
                                                     "그대로다) · 이 op 의 결함이다(보고와 입력을 알려 주세요)"});
    unapply();
    return refuse("내부 오류로 멈췄다 — 산출이 없다(output 자리의 앞 파일은 그대로다)");
}
