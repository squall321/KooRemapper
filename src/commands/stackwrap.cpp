// 적층을 EI 중립축 기준으로 옮긴 뒤 기준 셸에 감는 op — shellmap 의 "축=0 이 중립면" 전제를 실제로 맞춘다.
#include "stackwrap.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)

#include "assembly/ModelAssembler.h"
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "commands/core_ops.h"
#include "commands/neutralaxis.h"
#include "core/Mesh.h"
#include "parser/GridCardWalk.h"
#include "parser/KFileReader.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"

#include <cmath>
#include <cstdio>
#include <fstream>
#include <string>

using KooRemapper::ConsoleOutput;
using KooRemapper::Mesh;
using KooRemapper::KFileReader;
using KooRemapper::yamlStripComment;

namespace {

struct Config {
    std::string bentShell;
    std::string flatStack;
    std::string output;       // 접두어 — <output>.k 와 <output>_neutral.k 를 쓴다
    double thickness = 0.0;   // 0 = shellmap 자동 탐지
    int axis = 2;             // 적층 방향(중립축을 재는 축)
    bool shift = true;        // false = 옮기지 않고 그대로 감는다(대조용)
};

std::string trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r");
    return s.substr(a, b - a + 1);
}

std::string num(const char* f, double v) {
    char b[64];
    std::snprintf(b, sizeof(b), f, v);
    return std::string(b);
}

bool parseYaml(const std::string& path, Config& c, ConsoleOutput& console) {
    KooRemapper::YamlIn f(path);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + path) : f.error()); return false; }
    KooRemapper::yamlSkipBOM(f);
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        std::string t = trim(ln);
        if (t.empty() || t[0] == '#') continue;
        size_t cp = t.find(':');
        if (cp == std::string::npos) continue;
        const std::string key = trim(t.substr(0, cp));
        KooRemapper::yamlRefusePidKey("stackwrap", key);   // 파트를 고르는 칸은 받지 않는다 — rc 1(2026-12-23)
        // 값을 감싼 따옴표는 벗긴다(공통 규칙 — section · surfmesh 와 같다 · 12-02 전엔 따옴표째 경로 · 이름으로 읽었다)
        const std::string val = KooRemapper::yamlDecodeQuotedScalar(trim(yamlStripComment(t.substr(cp + 1))));
        // 빈 값은 글 칸에서만 「안 준 것」 이다 — 수 칸의 빈 값(`thickness:`)은 아래 수 읽기가 rc 1 로 알린다(2026-12-13 결정 「사람이 손으로 쓴 YAML 의
        //   key:(값 빠뜨림)는 rc 1」 · U4 — 예전엔 수 칸의 빈 값도 건너뛰어 기본값으로 돌았다). 수 칸은 값 전체가 수일 때만(Q3 — 예전 std::stod ·
        //   std::stoi 는 앞머리 수만 읽었다 · 「1,5」 → 1)
        if (val.empty() && key != "thickness") continue;
        try {
            if      (key == "bent_shell") c.bentShell = val;
            else if (key == "flat_stack") c.flatStack = val;
            else if (key == "output")     c.output = val;
            else if (key == "thickness")  c.thickness = KooRemapper::yamlReal("thickness", val);
            else if (key == "shift")      c.shift = (val == "true" || val == "yes" || val == "1");
            else if (key == "axis") {
                if      (val == "x") c.axis = 0;
                else if (val == "y") c.axis = 1;
                else if (val == "z") c.axis = 2;
                else { console.error("axis: 는 x, y, z 중 하나여야 한다 (받은 값: " + val + ")"); return false; }
            }
            else console.warning("모르는 키는 무시한다: " + key);
        } catch (const KooRemapper::YamlNumberError& e) {
            // 수 칸(사용자 결정 Q3 · U4) — 다른 단독 op 과 같은 꼴 「[<op>] <키> 를 수로 읽지 못했다 — '<값>'」
            console.error(std::string("[stackwrap] ") + e.what());
            return false;
        }
    }
    return true;
}

}  // namespace

int runStackWrap(const std::string& yamlFile, ConsoleOutput& console) {
    Config c;
    if (!parseYaml(yamlFile, c, console)) return 1;
    // ★YAML 안의 상대 경로 = 그 YAML 파일이 있는 폴더 기준(매뉴얼 §3.1(a) — 2026-11-07 전엔 이 op 만 작업 폴더 기준이라
    //   `stackwrap cfg/x.yaml` 이 cfg/ 옆의 파일을 못 찾고 작업 폴더에 썼다). 절대 경로는 그대로
    {
        const size_t cut = yamlFile.find_last_of("/\\");
        const std::string dir = (cut == std::string::npos) ? std::string() : yamlFile.substr(0, cut);
        c.bentShell = KooRemapper::yamlResolvePath(dir, c.bentShell);
        c.flatStack = KooRemapper::yamlResolvePath(dir, c.flatStack);
        c.output = KooRemapper::yamlResolvePath(dir, c.output);
    }
    if (c.bentShell.empty()) { console.error("bent_shell: 이 필요하다"); return 1; }
    if (c.flatStack.empty()) { console.error("flat_stack: 이 필요하다"); return 1; }
    if (c.output.empty())    { console.error("output: 이 필요하다"); return 1; }
    // 다른 접두사 op 과 같이 끝의 `.k` 는 뗀다 — `output: x.k` 가 `x.k.k` · `x.k_neutral.k` 를 쓰지 않게
    if (c.output.size() > 2 && c.output.compare(c.output.size() - 2, 2, ".k") == 0) c.output.resize(c.output.size() - 2);
    // ★쓰기 관문(2026-11-07 · output_guard) — <output>.k · <output>_neutral.k 가 bent_shell · flat_stack(그 인클루드까지) · 설정과
    //   같은 파일이면 쓰기 전에 거절한다. `_neutral.k` 는 bent_shell 을 읽기 **전에** 쓴다 — 같으면 옮긴 적층을 셸로 읽었다
    {
        auto reads = KooRemapper::output_guard::configAndModel(yamlFile, c.flatStack);
        for (auto& r : KooRemapper::output_guard::modelInputs(c.bentShell, "bent_shell")) reads.push_back(std::move(r));
        std::vector<std::string> writes{c.output + ".k"};
        if (c.shift) writes.push_back(c.output + "_neutral.k");
        if (KooRemapper::output_guard::refuse("stackwrap", writes, reads, console)) return 1;
        // `_neutral.k` 는 쓴 뒤 매핑의 입력으로 되읽는다 — 그 자리가 장치 · FIFO 면 끝나지 않는다(3차 4판 L-19 · `/dev/zero` 실측)
        if (c.shift)
            if (const std::string k = KooRemapper::output_guard::nonRegularWhy(c.output + "_neutral.k"); !k.empty()) {
                console.error("[stackwrap] 중간 산출 자리 " + c.output + "_neutral.k 가 " + k + "다 — 쓴 뒤 매핑의 입력으로 되읽으므로 보통 파일이어야 한다(아무 파일도 쓰지 않았다)");
                return 1;
            }
    }

    const char* axisName = c.axis == 0 ? "x" : (c.axis == 1 ? "y" : "z");

    console.header("Stack wrap (neutral-axis aligned)");
    console.keyValue("Bent shell", c.bentShell);
    console.keyValue("Flat stack", c.flatStack);
    console.keyValue("Stack axis", axisName);

    // ① 적층의 EI 중립축을 잰다
    KFileReader reader;
    Mesh mesh;
    try {
        mesh = reader.readFile(c.flatStack);
    } catch (const std::exception& e) {
        console.error("Failed to load flat stack: " + std::string(e.what()));
        return 1;
    }
    const NaResult na = computeNeutralAxis(mesh, c.axis, KooRemapper::shellElementThicknessOfDeck(c.flatStack, mesh, false));
    for (const auto& s : na.skipped) console.warning("중립축 제외: " + s);
    for (const auto& s : na.notes) console.warning("중립축 " + s);
    if (!na.ok) {
        console.error("중립축을 잴 수 없다 — 두께와 E 를 모두 읽은 파트가 0개다.");
        console.info("  적층의 모든 파트에 *MAT 와 (셸이면) *SECTION_SHELL 두께가 있어야 한다.");
        return 1;
    }
    console.keyValue("Layers", std::to_string(na.layers.size()));
    console.keyValue("Neutral axis", num("%.12g", na.neutral));
    console.keyValue("Geometric mid-plane", num("%.12g", na.geometric));
    console.keyValue("Stack extent", num("%.12g", na.stackLo) + " .. " + num("%.12g", na.stackHi));

    // ② 중립면이 축=0 에 오도록 옮긴다 — shellmap 이 그 전제로 법선 오프셋을 쓴다(§1-6)
    std::string mapInput = c.flatStack;
    if (!c.shift) {
        console.warning("shift: false — 옮기지 않고 그대로 감는다. shellmap 은 " +
                        std::string(axisName) + "=0 을 중립면으로 보므로 중립축이 " +
                        num("%.12g", na.neutral) + " 만큼 어긋난 채 매핑된다.");
    } else if (std::fabs(na.neutral) == 0.0) {
        console.info("중립축이 이미 " + std::string(axisName) + "=0 이다 — 옮길 것이 없다.");
    } else {
        const double d[3] = {c.axis == 0 ? -na.neutral : 0.0,
                             c.axis == 1 ? -na.neutral : 0.0,
                             c.axis == 2 ? -na.neutral : 0.0};
        KooRemapper::ModelAssembler asm_;
        if (!asm_.loadBaseModel(c.flatStack)) {
            console.error(asm_.getErrorMessage());
            return 1;
        }
        asm_.setOpLabel("stackwrap");   // 옮기는 op 관문(B3 · Q1)이 이 이름으로 말한다
        asm_.setNoFlattenKey(true);      // 이 op 엔 flatten_includes 가 없다 — 글 꼬리는 단독 squeeze 처럼(12차 RD C3)
        if (!asm_.applyTranslate(d[0], d[1], d[2])) {
            console.error(asm_.getErrorMessage());
            return 1;
        }
        const std::string shiftedPrefix = c.output + "_neutral";
        if (!asm_.writeOutput(shiftedPrefix)) {
            console.error(asm_.getErrorMessage());
            return 1;
        }
        for (const auto& m : asm_.infoMessages) console.info(m);
        mapInput = shiftedPrefix + ".k";
        console.keyValue("Shift applied", num("%.12g", -na.neutral) + " along " + axisName);
        console.success("Wrote shifted stack: " + mapInput);
    }

    if (mapInput == c.flatStack)   // 옮겼으면 조립기가 덱을 읽으며 말했다
        if (const std::string w = KooRemapper::midorder::tet10OrderWarning(mesh); !w.empty()) console.warning(w);

    // ③ 기준 셸에 감는다 — 매핑은 shellmap 과 **같은 경로**다(두 구현을 두지 않는다)
    const std::string outDeck = c.output + ".k";
    const int rc = runShellMapping(c.bentShell, mapInput, outDeck, c.thickness, console);
    if (rc != 0) {
        console.error("매핑이 실패했다 — 산출물을 믿지 말라.");
        return rc;
    }
    console.success("Stack wrap output: " + outDeck);
    return 0;
}
