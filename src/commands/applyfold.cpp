// linkage-fit 이 적은 군별 변환을 큰 덱에 찍는 op — 조용히 빠지는 절점이 하나도 없어야 한다.
#include "applyfold.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IncludeClosure.h"   // FlatDeck — flatten_includes
#include "parser/IncludeScan.h"      // 거절 안내 — 덱이 쪼개져 있나

#include "assembly/ModelAssembler.h"
#include "cli/ConsoleOutput.h"
#include "core/Mesh.h"
#include "core/Vector3D.h"
#include "parser/KFileReader.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <map>
#include <set>
#include <string>
#include <vector>

using KooRemapper::ConsoleOutput;
using KooRemapper::KFileReader;
using KooRemapper::Mesh;
using KooRemapper::Vector3D;
using KooRemapper::yamlStripComment;

namespace {

struct Group {
    std::set<int> parts;
    double angle = 0.0;
    Vector3D axis{0, 0, 1};
    Vector3D pivot{0, 0, 0};
    double slide = 0.0;
    int lineNo = 0;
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

// "[1, 2, 3]" → {1,2,3} — 칸마다 정수 전체(사용자 결정 Q3 · U4 · util/YamlComment.h yamlIntegerValue · 따옴표는 푼 값). 예전엔 std::stoi 가
//   앞머리 수만 읽어 「[1, 2x]」 를 {1, 2} 로 받았다
bool parseIntList(const std::string& v, std::set<int>& out) {
    std::string s = trim(v);
    if (s.size() < 2 || s.front() != '[' || s.back() != ']') return false;
    s = s.substr(1, s.size() - 2);
    std::string tok;
    for (char ch : s + ",") {
        if (ch == ',') {
            const std::string t = trim(tok);
            if (!t.empty()) {
                bool ok = false;
                const long long n = KooRemapper::yamlIntegerValue(KooRemapper::yamlDecodeQuotedScalar(t), ok);
                if (!ok || n < INT_MIN || n > INT_MAX) return false;
                out.insert(static_cast<int>(n));
            }
            tok.clear();
        } else {
            tok.push_back(ch);
        }
    }
    return !out.empty();
}

// "[1.0, 2.0, 3.0]" → Vector3D — 칸마다 유한한 수 전체(Q3 · U4 · yamlNumberValue — 예전 std::stod 는 「1x」 를 1 로 받았다)
bool parseVec3(const std::string& v, Vector3D& out) {
    std::string s = trim(v);
    if (s.size() < 2 || s.front() != '[' || s.back() != ']') return false;
    s = s.substr(1, s.size() - 2);
    std::vector<double> xs;
    std::string tok;
    for (char ch : s + ",") {
        if (ch == ',') {
            const std::string t = trim(tok);
            if (!t.empty()) {
                bool ok = false;
                const double d = KooRemapper::yamlNumberValue(KooRemapper::yamlDecodeQuotedScalar(t), ok);
                if (!ok) return false;
                xs.push_back(d);
            }
            tok.clear();
        } else {
            tok.push_back(ch);
        }
    }
    if (xs.size() != 3) return false;
    out = Vector3D(xs[0], xs[1], xs[2]);
    return true;
}

bool readGroups(const std::string& path, std::vector<Group>& groups, ConsoleOutput& console) {
    KooRemapper::YamlIn f(path, {}, {"parts", "axis", "pivot"});   // 논리 줄 — 여러 줄 값과 여러 줄 목록을 한 줄로 읽는다
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open groups file: " + path) : f.error()); return false; }
    KooRemapper::yamlSkipBOM(f);
    std::string ln;
    int lineNo = 0;
    bool inGroups = false;
    while (std::getline(f, ln)) {
        lineNo++;
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        const std::string t = trim(yamlStripComment(ln));
        if (t.empty()) continue;
        if (t == "groups:") { inGroups = true; continue; }
        if (!inGroups) continue;

        std::string body = t;
        const bool isItem = (body.rfind("- ", 0) == 0);
        if (isItem) {
            groups.push_back(Group());
            groups.back().lineNo = lineNo;
            body = trim(body.substr(2));
        }
        if (groups.empty()) continue;
        const size_t cp = body.find(':');
        if (cp == std::string::npos) continue;
        const std::string key = trim(body.substr(0, cp));
        const std::string val = trim(body.substr(cp + 1));
        Group& g = groups.back();
        if (key == "parts") {
            if (!parseIntList(val, g.parts)) {
                console.error(path + ":" + std::to_string(lineNo) + " parts 를 읽을 수 없다: " + val);
                return false;
            }
        } else if (key == "angle" || key == "slide") {   // 값 전체가 유한한 수(Q3 · U4 — 예전 std::stod 는 「90deg」 를 90 으로 받았다)
            bool ok = false;
            const double d = KooRemapper::yamlNumberValue(KooRemapper::yamlDecodeQuotedScalar(val), ok);
            if (!ok) {
                console.error(path + ":" + std::to_string(lineNo) + " " + key + (key == "angle" ? " 을" : " 를") + " 수로 읽지 못했다 — '" + val + "'");
                return false;
            }
            (key == "angle" ? g.angle : g.slide) = d;
        } else if (key == "axis") {
            if (!parseVec3(val, g.axis)) {
                console.error(path + ":" + std::to_string(lineNo) + " axis 를 읽을 수 없다: " + val);
                return false;
            }
        } else if (key == "pivot") {
            if (!parseVec3(val, g.pivot)) {
                console.error(path + ":" + std::to_string(lineNo) + " pivot 을 읽을 수 없다: " + val);
                return false;
            }
        }
        // translation·rms_residual 은 보고용이라 읽지 않는다
    }
    if (groups.empty()) { console.error("groups: 항목이 없다: " + path); return false; }
    for (const Group& g : groups) {
        if (g.parts.empty()) {
            console.error(path + ":" + std::to_string(g.lineNo) + " parts 가 비었다");
            return false;
        }
    }
    return true;
}

}  // namespace

int runApplyFold(const std::string& yamlFile, ConsoleOutput& console) {
    std::string model, groupsFile, output;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    {
        KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
        if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
        KooRemapper::yamlSkipBOM(f);
        std::string ln;
        while (std::getline(f, ln)) {
            if (!ln.empty() && ln.back() == '\r') ln.pop_back();
            const std::string t = trim(ln);
            if (t.empty() || t[0] == '#') continue;
            const size_t cp = t.find(':');
            if (cp == std::string::npos) continue;
            const std::string key = trim(t.substr(0, cp));
            KooRemapper::yamlRefusePidKey("applyfold", key);   // 파트를 고르는 칸은 받지 않는다 — rc 1(2026-12-23)
            // 값을 감싼 따옴표는 벗긴다(공통 규칙 — section · surfmesh 와 같다 · 12-02 전엔 따옴표째 경로 · 이름으로 읽었다)
            const std::string val = KooRemapper::yamlDecodeQuotedScalar(trim(yamlStripComment(t.substr(cp + 1))));
            if (val.empty()) continue;
            if      (key == "model")  model = val;
            else if (key == "groups") groupsFile = val;
            else if (key == "output") output = val;
            else if (key == "flatten_includes") { bool ok = true; flattenIncludes = KooRemapper::yamlBoolValue(val, ok); if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)"); }
            else console.warning("모르는 키는 무시한다: " + key);
        }
    }
    // ★YAML 안의 상대 경로 = 그 YAML 파일이 있는 폴더 기준(매뉴얼 §3.1(a) — 2026-11-07 전엔 이 op 만 작업 폴더 기준이라
    //   `applyfold cfg/x.yaml` 이 cfg/ 옆의 파일을 못 찾고 작업 폴더에 썼다). 절대 경로는 그대로
    {
        const size_t cut = yamlFile.find_last_of("/\\");
        const std::string dir = (cut == std::string::npos) ? std::string() : yamlFile.substr(0, cut);
        model = KooRemapper::yamlResolvePath(dir, model);
        groupsFile = KooRemapper::yamlResolvePath(dir, groupsFile);
        output = KooRemapper::yamlResolvePath(dir, output);
    }
    if (model.empty())      { console.error("model: 이 필요하다"); return 1; }
    if (groupsFile.empty()) { console.error("groups: (linkage-fit 산출 yaml)이 필요하다"); return 1; }
    if (output.empty())     { console.error("output: 이 필요하다"); return 1; }
    // 다른 접두사 op(matdb · load · matswap · cclip · assemble …)과 같이 끝의 `.k` 는 뗀다 — `output: x.k` 가 `x.k.k` 를
    // 쓰지 않게(pyKooCAE REMAP 스텝은 `output: Remap_dti.k` 를 넣고 그 이름의 덱을 찾는다)
    if (output.size() > 2 && output.compare(output.size() - 2, 2, ".k") == 0) output.resize(output.size() - 2);
    // ★쓰기 관문(2026-11-07 · output_guard) — <output>.k 가 모델(그 인클루드까지) · groups · 설정과 같은 파일이면 거절한다
    {
        auto reads = KooRemapper::output_guard::configAndModel(yamlFile, model);
        reads.push_back({groupsFile, "groups"});
        if (KooRemapper::output_guard::refuse("applyfold", {output + ".k"}, reads, console)) return 1;
    }

    std::vector<Group> groups;
    if (!readGroups(groupsFile, groups, console)) return 1;

    console.header("Apply fold (per-group rigid transforms)");
    console.keyValue("Model", model);
    console.keyValue("Groups file", groupsFile);
    console.keyValue("Groups", std::to_string(groups.size()));

    // `flatten_includes` — 펼친 덱(주 덱 옆 임시 파일)을 읽고 고친다. 이 op 은 메시와 엔진 둘 다 덱을 읽으므로 경로째 바꾼다.
    KooRemapper::include_closure::FlatDeck flat;
    if (flattenIncludes) {
        std::string why;
        if (!flat.make(model, why)) { console.error("flatten_includes: " + why); return 1; }
        if (flat.active()) {
            console.info("flatten_includes: 인클루드 " + std::to_string(flat.files()) + "개를 펼쳐 한 덱으로 고친다 — 산출은 홀로 선다");
            model = flat.path();
        }
    }
    KFileReader reader;
    Mesh mesh;
    try {
        mesh = reader.readFile(model);
    } catch (const std::exception& e) {
        console.error("Failed to load model: " + std::string(e.what()));
        return 1;
    }

    // 파트별 절점 — 절점에는 파트가 없으니 요소에서 모은다
    std::map<int, std::set<int>> partNodes;
    // 2차 솔리드는 중간절점까지 — 강체 변환(applyRigidTransform)이 중간절점도 옮긴다. 여기서 코너만 세면 옮긴 중간절점이
    // 「옮기지 말아야 할 절점」 으로 잡힌다(2026-12-04 · D17 op 사례)
    for (const auto& [eid, e] : mesh.elements) {
        (void)eid;
        mesh.forEachElementNode(e, [&](int nid) { partNodes[e.partId].insert(nid); });
    }

    // ★ 안전장치 ① — yaml 이 가리키는 파트가 덱에 **다 있나**
    std::vector<int> missingParts;
    for (const Group& g : groups)
        for (int pid : g.parts)
            if (partNodes.find(pid) == partNodes.end()) missingParts.push_back(pid);
    if (!missingParts.empty()) {
        std::string s;
        for (int pid : missingParts) s += (s.empty() ? "" : ", ") + std::to_string(pid);
        console.error("groups 가 가리키는 파트가 덱에 없다: " + s);
        console.info("  변환을 조용히 버리지 않는다 — 덱과 groups 가 맞는지 보라.");
        if (!flattenIncludes && KooRemapper::include_scan::scanFile(model).count > 0)
            console.info("  이 덱은 *INCLUDE 로 쪼개져 있다 — 파트가 인클루드 안에 있으면 `flatten_includes: true` 로 펼쳐 한 덱으로 고친다");
        return 1;
    }

    // ★ 안전장치 ② — 두 군이 **같은 절점**을 나눠 가지면 접힘이 정의되지 않는다
    std::map<int, int> nodeGroup;   // nid -> group index
    long long shared = 0;
    for (size_t gi = 0; gi < groups.size(); ++gi) {
        for (int pid : groups[gi].parts) {
            for (int nid : partNodes[pid]) {
                auto it = nodeGroup.find(nid);
                if (it != nodeGroup.end() && it->second != (int)gi) shared++;
                else nodeGroup[nid] = (int)gi;
            }
        }
    }
    if (shared > 0) {
        console.error("두 군이 같은 절점 " + std::to_string(shared) +
                      "개를 나눠 가진다 — 어느 변환을 찍어야 할지 정의되지 않는다.");
        console.info("  그 파트들은 절점으로 붙어 있다. `disconnect` 로 떼고 다시 하라.");
        return 1;
    }

    auto [b0min, b0max] = mesh.getBoundingBox();

    KooRemapper::ModelAssembler asm_;
    if (!asm_.loadBaseModel(model)) { console.error(asm_.getErrorMessage()); return 1; }
    asm_.setOpLabel("applyfold");   // 옮기는 op 관문(B3 · Q1)이 이 이름으로 말한다

    console.println("");
    console.println("  group   parts                 angle[deg]       slide     nodes moved");
    long long totalMoved = 0;
    for (size_t gi = 0; gi < groups.size(); ++gi) {
        const Group& g = groups[gi];
        long long moved = 0;
        if (!asm_.applyRigidTransform(g.parts, g.axis, g.angle, g.pivot, g.slide, &moved)) {
            console.error(asm_.getErrorMessage());
            return 1;
        }
        // ★ 안전장치 ③ — 그 군의 절점을 **전부** 옮겼나
        long long expect = 0;
        {
            std::set<int> u;
            for (int pid : g.parts) u.insert(partNodes[pid].begin(), partNodes[pid].end());
            expect = (long long)u.size();
        }
        std::string parts;
        for (int pid : g.parts) parts += (parts.empty() ? "" : ",") + std::to_string(pid);
        if (parts.size() > 20) parts = parts.substr(0, 17) + "...";
        char row[256];
        std::snprintf(row, sizeof(row), "%7zu   %-20s %12.6f %11.4g %15lld",
                      gi + 1, parts.c_str(), g.angle, g.slide, moved);
        console.println(row);
        if (moved != expect) {
            console.error("군 " + std::to_string(gi + 1) + ": 절점 " + std::to_string(expect) +
                          "개 중 " + std::to_string(moved) + "개만 옮겼다 — " +
                          std::to_string(expect - moved) + "개가 빠졌다.");
            return 1;
        }
        totalMoved += moved;
    }
    console.println("");

    if (!asm_.writeOutput(output)) { console.error(asm_.getErrorMessage()); return 1; }
    for (const auto& m : asm_.infoMessages) console.info(m);

    const std::string outDeck = output + ".k";
    Mesh after;
    try {
        after = reader.readFile(outDeck);
    } catch (const std::exception& e) {
        console.error("산출 덱을 되읽을 수 없다: " + std::string(e.what()));
        return 1;
    }

    // ★ 안전장치 ④ — 되읽어 절점 수가 같나. 하나라도 사라지면 실패다.
    if (after.getNodeCount() != mesh.getNodeCount()) {
        console.error("되읽은 절점 수가 다르다: " + std::to_string(mesh.getNodeCount()) +
                      " → " + std::to_string(after.getNodeCount()));
        return 1;
    }
    // 되읽은 좌표가 **요구한 변환과 같은가.** "움직였나" 로 보면 안 된다 — 회전축 위의 절점은
    // 제대로 변환해도 제자리에 남는다(45도 힌지 예제에서 축 위 절점 2개가 그렇다). 그래서
    // 기대 좌표를 다시 계산해 대조한다. 이것이 더 센 검사이기도 하다.
    const double modelSize = (b0max - b0min).magnitude();
    const double tol = 1e-6 * std::max(1.0, modelSize);
    double worstDev = 0.0;
    long long offTransform = 0, movedButShouldNot = 0;
    for (const auto& [nid, n] : mesh.nodes) {
        auto it = after.nodes.find(nid);
        if (it == after.nodes.end()) continue;
        auto gi = nodeGroup.find(nid);
        if (gi == nodeGroup.end()) {
            if ((it->second.position - n.position).magnitude() > tol) movedButShouldNot++;
            continue;
        }
        const Group& g = groups[gi->second];
        const double am = g.axis.magnitude();
        const Vector3D u = (am > 1e-12) ? g.axis * (1.0 / am) : Vector3D(0, 0, 1);
        const double t = g.angle * M_PI / 180.0;
        const double c = std::cos(t), sn = std::sin(t);
        const Vector3D v = n.position - g.pivot;
        const Vector3D want = v * c + u.cross(v) * sn + u * (u.dot(v) * (1.0 - c)) + g.pivot + u * g.slide;
        const double dev = (it->second.position - want).magnitude();
        worstDev = std::max(worstDev, dev);
        if (dev > tol) offTransform++;
    }
    console.keyValue("Nodes", std::to_string(mesh.getNodeCount()));
    console.keyValue("Nodes in a group", std::to_string((long long)nodeGroup.size()));
    console.keyValue("Nodes moved", std::to_string(totalMoved));
    console.keyValue("Max transform deviation", num("%.6g", worstDev) +
                     " (tol " + num("%.3g", tol) + ")");
    console.keyValue("Off-transform nodes", std::to_string(offTransform));
    console.keyValue("Moved but should not", std::to_string(movedButShouldNot));
    if (offTransform > 0 || movedButShouldNot > 0) {
        console.error("되읽은 좌표가 요구한 변환과 다르다 — 산출물을 믿지 말라.");
        return 1;
    }

    auto [b1min, b1max] = after.getBoundingBox();
    console.keyValue("bbox before", b0min.toString() + " .. " + b0max.toString());
    console.keyValue("bbox after", b1min.toString() + " .. " + b1max.toString());

    // 바이트 크기 — 고정폭이라 좌표만 바뀌면 크기가 같아야 한다
    std::ifstream fa(model, std::ios::binary | std::ios::ate);
    std::ifstream fb(outDeck, std::ios::binary | std::ios::ate);
    if (fa.is_open() && fb.is_open()) {
        long long sa = (long long)fa.tellg();
        const long long sb = (long long)fb.tellg();
        char head[3] = {0, 0, 0};
        fa.seekg(0);
        // 맨 앞 BOM 은 떼고 읽어 산출에 싣지 않는다 — 덱 내용끼리 견준다(안 빼면 좌표가 그대로여도 세 바이트 차로 아래 경고가 났다)
        if (fa.read(head, 3) && std::string(head, 3) == "\xEF\xBB\xBF") sa -= 3;
        console.keyValue("Byte size", std::to_string(sa) + " → " + std::to_string(sb));
        if (sa != sb)
            console.warning(std::string("바이트 크기가 달라졌다(") + (sb > sa ? "+" : "") + std::to_string(sb - sa) +   // 예전엔 `%+lld` 에 실수를 넘겨 엉뚱한 숫자
                            ") — 좌표가 칸 폭을 넘었을 수 있다. 큰 좌표를 확인하라.");
    }

    console.success("Apply fold output: " + outDeck);
    return 0;
}
