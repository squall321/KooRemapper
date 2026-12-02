// 파트별 경계면을 삼각형 메시(바이너리 + 요지 JSON)로 내는 op — 웹 3D 뷰어 · 실시간 단면 비교가 읽는다.
//
// 왜 **파트별** 경계면인가 (group-view-1202 계획 B). `surfview` 는 덱 전체의 자유면만 그린다 — 두 파트가 맞닿은 면은 두 번 나와
// 묻히고, 그래서 적층의 층 경계가 사라진다. 뷰어는 평면으로 잘라 속을 보여 주고 그 단면에서 층 경계가 보여야 두 과제를 견줄 수 있다.
// 그래서 면을 **파트 안에서** 센다 — 한 파트 안에서 한 번만 나오는 면을 낸다. 같은 파트의 두 요소가 나눠 가진 면은 빠지고, 두 파트
// 사이 면은 파트마다 하나씩(감김은 각자 바깥) 남는다. 대가는 묻힌 경계면만큼 삼각형이 는다는 것이고, 그 수를 `faces.interfaces` 로 말한다.
//
// ★두 갈래(2026-12-02 — 실사용 덱이 파트별로는 너무 컸다: 611 MB 덱이 삼각형 1,081만 · `.bin` 209 MB).
//   · `outer_only: true` — 덱 **전체의** 바깥 면만 낸다(surfview 의 자유면과 같은 셈). 솔리드 · 두께 셸 면은 모든 파트를 통틀어 한 번만
//     나오면 낸다. 셸은 늘 내되 같은 절점 집합은 하나만(파트 번호가 작은 쪽), 셸이 덮은 솔리드 면은 바깥이 아니다(아래 「셸이 덮은 면」).
//     삼각형은 제 요소의 파트에 붙고 파트 차례로 놓인다. 파트 사이 면이 없으니 `faces.interfaces` 는 0 이다.
//   · `pids: [..]` — 그 파트의 삼각형만 낸다. 파트별 갈래는 고른 파트의 면만 세고(다른 파트는 볼 일이 없다), 바깥 갈래는 바깥을 덱
//     전체에서 가린 뒤 고른 파트 것만 남긴다. 요소가 없는 번호는 `pids_missing` 에 적고, 하나도 없으면 아무것도 쓰지 않는다.
//   셸이 덮은 면 — surfview 는 셸과 솔리드를 한 셈에 넣어, 솔리드 윗면에 얹힌 셸이 그 면과 **함께** 사라진다(실측 HEX8 + 윗면 셸 →
//   5면 · 삼각형 10 — 구멍). 바깥 갈래는 솔리드 면이 바깥이 아니라는 데까지만 surfview 를 따르고 셸은 낸다(6면 · 12 — 구멍이 없다).
//
// 면 표는 위상 정본(`topo::facesOf`)이다(TET4 를 육면체 표로 세면 가짜 면이 나온다 — `surfview` 머리말). 2차 솔리드는 그림 op 과 같은
// 판정(`figure::secondOrderSolidPids`)을 쓰되 **거절하지 않고 그 파트만 뺀다** — 뷰어는 나머지라도 보여야 한다. 뺀 파트와 까닭은 JSON 에
// 적는다. 보 · 이산 · 질량 요소는 리더가 메시에 담지 않으므로 닫힘의 카드를 따로 세어 둔다(면이 없어 내지 않는다).
//
// 산출 형식 — 받는 쪽(백엔드 API · 콘솔 뷰어)이 이 꼴로 읽는다. 바꾸면 version 을 올린다.
//   <output>_surfmesh.bin  — 리틀 엔디언 · 빈틈 없음: "KRSM" · u32 version(1) · u32 n_vertices · u32 n_triangles · u32 n_parts ·
//                            f32[3V] 위치 xyz · u32[V] 꼭짓점의 덱 절점 번호 · u32[3T] 꼭짓점 차례 · u32[T] 삼각형의 덱 요소 번호
//   <output>_surfmesh.json — 파트 표(pid 오름차순 — 파트마다 삼각형 한 구간) · 면 셈 · 뺀 것 · 알림
// 꼭짓점은 낸 삼각형이 쓰는 절점만, 처음 쓰인 차례로 모은다(파트 차례라 한 파트의 꼭짓점이 대개 붙어 있다).
//
// 메모리 — 면을 해시 표 대신 **정렬**로 센다. 파트별 갈래는 파트마다 — 한 번에 쥐는 것은 가장 큰 (고른) 파트의 면 기록(24 바이트 × 면)
// 뿐이다. 바깥 갈래는 덱 전체의 면 기록을 한 번 정렬한다. 삼각형은 `max_triangles` 까지만 담는다(넘으면 세기만 하고 아무것도 쓰지 않는다).
#include "surfmesh.h"
#include "parser/DeckScan.h"            // 키워드 줄 · 토큰 — 리더와 같은 1열 규칙
#include "parser/DeckWriter.h"          // 쓰기 실패를 공용 기록에(3차 4판 L-18)
#include "parser/ElementCardLayout.h"   // 보 족 카드 한 장의 줄 수(`auxElementCard`)
#include "parser/IncludeClosure.h"      // 닫힘의 파일 — 보 족을 셀 때
#include "parser/OutputGuard.h"         // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)

#include "cli/ConsoleOutput.h"
#include "core/Mesh.h"
#include "core/Platform.h"
#include "parser/KFileReader.h"
#include "util/FigureSvg.h"
#include "util/YamlComment.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

// 바이너리는 메모리의 바이트를 그대로 쓴다 — 리틀 엔디언 박스에서만 맞다(배포 대상 x86-64)
#if defined(__BYTE_ORDER__) && defined(__ORDER_LITTLE_ENDIAN__)
static_assert(__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__, "surfmesh 바이너리는 리틀 엔디언이다 — 바이트를 그대로 쓰는 자리를 고쳐라");
#endif

using namespace KooRemapper;

namespace {

struct Config {
    std::string model, output;
    long long maxTriangles = 8000000;   // 브라우저가 받을 크기의 상한 — 넘으면 아무것도 쓰지 않는다
    bool outerOnly = false;             // true = 덱 전체의 바깥 면만(파트 사이 면 없음)
    bool hasPids = false;               // pids 를 줬다(null · 빈 값은 주지 않은 것)
    std::set<int> pids;
};

// 정수 하나 — 글자 전체가 양의 정수여야 한다(「1.5」 · 「3a」 를 앞자리로 읽지 않는다)
bool positiveInt(const std::string& s, int& out) {
    if (s.empty()) return false;
    size_t used = 0;
    long long v = 0;
    try { v = std::stoll(s, &used); } catch (const std::exception&) { return false; }
    if (used != s.size() || v < 1 || v > 2147483647LL) return false;
    out = static_cast<int>(v);
    return true;
}

std::string trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r");
    return s.substr(a, b - a + 1);
}

bool parseYaml(const std::string& path, Config& c, ConsoleOutput& console) {
    std::ifstream f(path);
    if (!f.is_open()) { console.error("Cannot open: " + path); return false; }
    KooRemapper::yamlSkipBOM(f);
    std::string ln;
    bool inPids = false;   // `pids:` 아래 `- 3` 꼴 목록을 읽는 중
    auto addPid = [&](const std::string& raw) {
        const std::string tok = yamlDecodeQuotedScalar(trim(raw));
        int v = 0;
        if (!positiveInt(tok, v)) {
            console.error("pids 의 항목은 양의 정수(파트 번호)여야 한다: " + tok);
            return false;
        }
        c.pids.insert(v);
        c.hasPids = true;
        return true;
    };
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        const std::string t = trim(ln);
        if (t.empty() || t[0] == '#') continue;
        if (inPids && t[0] == '-' && (t.size() == 1 || t[1] == ' ' || t[1] == '\t')) {
            if (!addPid(yamlStripComment(t.substr(1)))) return false;
            continue;
        }
        inPids = false;
        const size_t cp = t.find(':');
        if (cp == std::string::npos) continue;
        const std::string key = trim(t.substr(0, cp));
        // 값을 감싼 따옴표는 벗긴다(공통 규칙 — 플랫폼이 쓰는 YAML 은 공백 든 이름을 따옴표로 싼다)
        const std::string val = yamlDecodeQuotedScalar(trim(yamlStripComment(t.substr(cp + 1))));
        if (key == "pids") {
            // 흐름 꼴 `[1, 2]` · 한 값 `3` · 아래 `- 1` 목록. 빈 값 · null · ~ 는 주지 않은 것(덱 전체), `[]` 은 고른 것이 없어 거절한다
            if (val.empty()) { inPids = true; continue; }
            if (val == "null" || val == "~") continue;
            if (val.front() == '[') {
                if (val.back() != ']') { console.error("pids 의 ']' 가 없다: " + val); return false; }
                const std::string inner = trim(val.substr(1, val.size() - 2));
                if (inner.empty()) {
                    console.error("pids 가 비었다([]) — 키를 빼면 덱 전체, 아니면 파트 번호를 적어라");
                    return false;
                }
                size_t a = 0;
                while (a <= inner.size()) {
                    const size_t b = inner.find(',', a);
                    if (!addPid(inner.substr(a, b == std::string::npos ? std::string::npos : b - a))) return false;
                    if (b == std::string::npos) break;
                    a = b + 1;
                }
            } else if (!addPid(val)) {
                return false;
            }
            continue;
        }
        if (val.empty()) continue;
        try {
            if      (key == "model")  c.model = val;
            else if (key == "output") c.output = val;
            else if (key == "max_triangles") {
                size_t used = 0;
                const long long v = std::stoll(val, &used);
                if (used != val.size() || v < 1 || v > 0xFFFFFFFFLL) {
                    console.error("max_triangles 는 1 ~ 4294967295 의 정수여야 한다: " + val);
                    return false;
                }
                c.maxTriangles = v;
            }
            else if (key == "outer_only") {
                bool ok = false;
                c.outerOnly = yamlBoolValue(val, ok);
                if (!ok) { console.error("outer_only 는 true 또는 false 여야 한다: " + val); return false; }
            }
            else console.warning("모르는 키는 무시한다: " + key);
        } catch (const std::exception&) {
            console.error("숫자를 읽을 수 없다: " + key + ": " + val);
            return false;
        }
    }
    return true;
}

// 면 하나 — 열쇠(정렬한 고유 절점 번호 · 삼각면은 넷째 칸이 0)와 그 파트의 몇째 요소 · 몇째 면인가
struct FaceRec {
    int k[4];
    uint32_t ei;
    uint8_t fi;
};

bool sameKey(const int* a, const int* b) { return a[0] == b[0] && a[1] == b[1] && a[2] == b[2] && a[3] == b[3]; }

bool keyLess(const int* a, const int* b) {
    for (int i = 0; i < 4; ++i)
        if (a[i] != b[i]) return a[i] < b[i];
    return false;
}

// 열쇠 — 양수 절점만 · 고유 · 정렬(surfview 와 같은 판정). 셋 미만이면 면이 아니다(변 · 점으로 찌그러졌다)
bool faceKey(const Element& e, const topo::Face& fd, int k[4]) {
    int ids[4];
    int n = 0;
    for (int j = 0; j < fd.n; ++j) {
        const int nid = e.nodeIds[fd.v[j]];
        if (nid > 0) ids[n++] = nid;
    }
    std::sort(ids, ids + n);
    n = static_cast<int>(std::unique(ids, ids + n) - ids);
    if (n < 3) return false;
    for (int j = 0; j < 4; ++j) k[j] = (j < n) ? ids[j] : 0;
    return true;
}

// 면 하나를 삼각형으로 — 사각면은 (0,1,2) · (0,2,3), 감김은 위상 표 그대로. 같은 절점을 두 번 쓰는 삼각형(찌그러진 사각면을
// 쪼갠 쪽 · 삼각 셸 `[a,b,c,c]` 의 둘째)은 내지 않는다 — 면적이 0 이고 뷰어의 법선 셈을 망친다.
template <class F>
void faceTriangles(const Element& e, const topo::Face& fd, F&& out) {
    const int a = e.nodeIds[fd.v[0]], b = e.nodeIds[fd.v[1]], c = e.nodeIds[fd.v[2]];
    auto put = [&](int x, int y, int z) {
        if (x != y && y != z && x != z) out(x, y, z);
    };
    put(a, b, c);
    if (fd.n == 4) put(a, c, e.nodeIds[fd.v[3]]);
}

struct Tri {
    int n[3];
    int eid;
};

// ── 면이 없는 요소(보 · 이산 · 안전띠 · 플롯 · 질량) — 리더는 이 족을 메시에 담지 않는다. 닫힘의 파일을 흘려 읽어 카드만 센다. ──
// 카드 한 장의 줄 수는 공용 판정기(`auxElementCard`)가 말한다. 줄 수를 확정할 수 없는 변형은 세지 않고 이름을 적는다(짐작하지 않는다).
struct LineScan {
    long long total = 0;
    std::map<std::string, long long> byKeyword;
    std::set<std::string> unsure;
    std::string error;   // 닫힘을 못 읽었다
};

LineScan countLineElements(const std::string& model) {
    LineScan s;
    std::vector<std::string> paths{model};
    try {
        const auto clo = include_closure::readPaths(model);
        for (const auto& f : clo.files) paths.push_back(f.path);
    } catch (const std::exception& e) {
        s.error = e.what();
        return s;
    }
    for (const auto& p : paths) {
        std::ifstream in(p, std::ios::binary);
        if (!in.is_open()) continue;
        std::string line, kw;
        AuxElementCard aux;
        bool on = false;
        int remaining = 0;
        while (std::getline(in, line)) {
            if (!line.empty() && line.back() == '\r') line.pop_back();
            if (deckscan::isKeywordLine(line)) {
                const std::string tok = deckscan::kwBare(deckscan::keywordToken(line));
                if (tok == "*END") break;                    // 그 파일은 여기서 끝난다(닫힘과 같다)
                on = false;
                remaining = 0;
                if (tok.rfind("*ELEMENT_", 0) != 0) continue;
                aux = auxElementCard(line);
                if (aux.family == AuxFamily::NONE) continue;   // 격자 족 · 모르는 변형 — 리더 소관
                if (!aux.supported) { s.unsure.insert(aux.keyword); continue; }
                if (!aux.hasEid) continue;                     // 질량 얹기(`*ELEMENT_MASS_PART`)는 요소가 아니다
                on = true;
                kw = aux.keyword;
                continue;
            }
            if (!on) continue;
            const size_t g = line.find_first_not_of(" \t");
            if (g != std::string::npos && line[g] == '$') continue;
            if (remaining > 0) { --remaining; continue; }   // 옵션 카드 — 비워 둔 줄도 카드다
            if (g == std::string::npos) continue;            // 카드 밖의 빈 줄
            if (!std::isdigit(static_cast<unsigned char>(line[g]))) continue;   // 요소 번호로 시작하지 않는 줄(제목)은 카드가 아니다
            ++s.total;
            ++s.byKeyword[kw];
            remaining = aux.lines - 1;
        }
    }
    return s;
}

// ── JSON ──
std::string jesc(const std::string& s) {
    std::string o;
    o.reserve(s.size() + 8);
    for (char ch : s) {
        const unsigned char u = static_cast<unsigned char>(ch);
        switch (ch) {
            case '"':  o += "\\\""; continue;
            case '\\': o += "\\\\"; continue;
            case '\n': o += "\\n";  continue;
            case '\r': o += "\\r";  continue;
            case '\t': o += "\\t";  continue;
            default: break;
        }
        if (u < 0x20) {
            char b[8];
            std::snprintf(b, sizeof(b), "\\u%04x", u);
            o += b;
        } else {
            o += ch;
        }
    }
    return o;
}

// 덱 바이트(파트 제목 · 파일 이름)는 CP949 일 수 있다 — UTF-8 이 아니면 JSON 이 안 읽힌다. 비 ASCII 를 `?` 로 바꾸고 센다(그림 op 과 같은 규율)
std::string jtext(const std::string& s, int& notUtf8) {
    if (figure::isUtf8(s)) return "\"" + jesc(s) + "\"";
    ++notUtf8;
    return "\"" + jesc(figure::asciiOnly(s)) + "\"";
}

std::string jnum(float v) {
    if (!std::isfinite(v)) return "null";
    char b[32];
    std::snprintf(b, sizeof(b), "%.9g", static_cast<double>(v));   // f32 를 되읽어 같은 값이 되는 자릿수
    return b;
}

std::string jvec(const float* v) { return "[" + jnum(v[0]) + ", " + jnum(v[1]) + ", " + jnum(v[2]) + "]"; }

struct Box {
    float mn[3] = {0, 0, 0}, mx[3] = {0, 0, 0};
    bool any = false;
    void add(const float* p) {
        for (int i = 0; i < 3; ++i) {
            if (!any || p[i] < mn[i]) mn[i] = p[i];
            if (!any || p[i] > mx[i]) mx[i] = p[i];
        }
        any = true;
    }
};

}  // namespace

int runSurfMesh(const std::string& yamlFile, ConsoleOutput& console) {
    Config c;
    if (!parseYaml(yamlFile, c, console)) return 1;
    // YAML 안의 상대 경로 = 그 YAML 파일이 있는 폴더 기준(매뉴얼 §3.1(a)). 절대 경로는 그대로
    {
        const size_t cut = yamlFile.find_last_of("/\\");
        const std::string dir = (cut == std::string::npos) ? std::string() : yamlFile.substr(0, cut);
        c.model = KooRemapper::yamlResolvePath(dir, c.model);
        c.output = KooRemapper::yamlResolvePath(dir, c.output);
    }
    if (c.model.empty())  { console.error("model: 이 필요하다"); return 1; }
    if (c.output.empty()) { console.error("output: 이 필요하다"); return 1; }
    const std::string binPath = c.output + "_surfmesh.bin";
    const std::string jsonPath = c.output + "_surfmesh.json";
    // ★쓰기 관문(output_guard) — 두 산출이 설정 · 모델 · 그 인클루드와 같은 파일이면 읽기 · 쓰기 전에 거절한다
    if (KooRemapper::output_guard::refuse("surfmesh", {binPath, jsonPath},
                                          KooRemapper::output_guard::configAndModel(yamlFile, c.model), console))
        return 1;

    KFileReader reader;
    Mesh mesh;
    std::string closureNote;   // 닫힘을 어떻게 읽었나
    try {
        mesh = reader.readFileWithIncludes(c.model, &closureNote);   // 인클루드 닫힘까지 — 마스터 덱도 낸다
    } catch (const std::exception& e) {
        console.error("Failed to load mesh: " + std::string(e.what()));
        return 1;
    }
    if (mesh.elements.empty()) {
        console.error("요소가 없다 — 이 덱에는 기하가 없다. 아무것도 쓰지 않는다.");
        if (!closureNote.empty()) console.info("  " + closureNote);
        return 1;
    }

    console.header(std::string(c.outerOnly ? "Surface mesh (outer surface): " : "Surface mesh (per-part boundary faces): ") +
                   Platform::getFilename(c.model));
    std::vector<std::string> notes;
    if (!closureNote.empty()) {
        console.info(closureNote);
        notes.push_back(closureNote);
    }

    std::map<int, std::vector<const Element*>> byPart;   // pid 오름차순 · 파트 안은 요소 번호 차례
    for (const auto& [eid, e] : mesh.elements) byPart[e.partId].push_back(&e);

    // ── 고른 파트(pids) — 요소가 없는 번호는 적고, 하나도 없으면 아무것도 쓰지 않는다 ──
    auto listed = [&](int pid) { return !c.hasPids || c.pids.count(pid) > 0; };
    std::vector<int> pidsMissing;
    if (c.hasPids) {
        for (int p : c.pids)
            if (!byPart.count(p)) pidsMissing.push_back(p);
        std::string ms;
        for (int p : pidsMissing) ms += (ms.empty() ? "" : ", ") + std::to_string(p);
        if (pidsMissing.size() == c.pids.size()) {
            console.error("pids 가 고른 파트가 덱에 하나도 없다(요소가 있는 파트가 아니다): " + ms + " — 아무것도 쓰지 않는다.");
            return 1;
        }
        if (!pidsMissing.empty()) {
            const std::string n = "pids 가운데 덱에 요소가 없는 파트 번호: " + ms;
            console.warning(n);
            notes.push_back(n);
        }
    }

    // ★기하를 믿을 수 없는 2차 솔리드 파트는 **빼고** 나머지를 낸다(그림 op 은 거절한다 — 판정은 같은 함수다).
    //   코너를 아는 2차 솔리드는 코너로 내고 그렇다고 적는다. 적는 것은 이 실행이 본 파트다 — 파트별 갈래는 고른 파트, 바깥 갈래는
    //   덱 전체(뺀 파트의 면은 셈에 들지 않아 이웃의 맞닿은 면이 바깥이 된다 — 그래서 고르지 않은 파트라도 적는다).
    std::set<int> skipPid;
    std::vector<int> skipShown;
    std::string why2nd;
    {
        const auto bad2nd = figure::secondOrderSolidPids(mesh);
        std::vector<std::pair<int, int>> shown;
        for (const auto& pe : bad2nd) {
            skipPid.insert(pe.first);
            if (c.outerOnly || listed(pe.first)) {
                shown.push_back(pe);
                skipShown.push_back(pe.first);
            }
        }
        if (!shown.empty()) {
            why2nd = figure::secondOrderSolidWhy(shown, mesh) + " — 그 파트는 빼고 나머지를 낸다";
            console.warning(why2nd);
        }
        std::vector<std::pair<int, int>> corner2nd;
        for (const auto& pe : figure::secondOrderCornerPids(mesh))
            if (listed(pe.first)) corner2nd.push_back(pe);
        if (!corner2nd.empty()) {
            const std::string n = figure::secondOrderCornerNote(corner2nd);
            console.info(n);
            notes.push_back(n);
        }
    }
    if (!mesh.readerLostElements.empty()) {
        size_t lost = 0;
        for (const auto& pl : mesh.readerLostElements) lost += pl.second;
        const std::string n = "리더가 같은 번호의 뒤 카드에 덮여 잃은 요소 " + std::to_string(lost) +
                              "개 — 그 요소의 면은 없다(번호가 족을 건너 겹친다 · `info` 가 자리를 말한다)";
        console.warning(n);
        notes.push_back(n);
    }

    struct PartOut {
        int pid = 0;
        std::string title, kind;
        size_t nElements = 0, nShell = 0, nSolidLike = 0;   // 솔리드 · 두께 셸을 함께 센 수(면 기록 자리를 잡는 데 쓴다)
        size_t first = 0, count = 0;                        // 삼각형 구간
        Box box;
    };
    struct EmitKey {   // 낸 면의 열쇠 — 다른 파트에도 나오면 파트 사이 면이다(파트별 갈래만)
        int k[4];
        int pid;
    };
    std::vector<PartOut> parts;
    std::vector<Tri> tris;
    std::vector<EmitKey> emitted;
    const unsigned long long maxTri = static_cast<unsigned long long>(c.maxTriangles);
    unsigned long long triTotal = 0;
    long long faceBoundary = 0, faceDegenerate = 0, shellDup = 0, noFaceElems = 0;

    // 파트 하나의 머리 — 제목 · 꼴(solid · shell · tshell · mixed) · 요소 수
    auto partHead = [&](int pid, const std::vector<const Element*>& elems) {
        PartOut po;
        po.pid = pid;
        po.nElements = elems.size();
        auto pit = mesh.parts.find(pid);
        if (pit != mesh.parts.end()) po.title = pit->second.name;
        size_t nSolid = 0, nTshell = 0;
        for (const Element* e : elems) {
            if (e->type == ElementType::QUAD4) ++po.nShell;
            else if (mesh.thickShellIds.count(e->id)) ++nTshell;
            else ++nSolid;
        }
        po.nSolidLike = nSolid + nTshell;
        const int kinds = (nSolid > 0) + (po.nShell > 0) + (nTshell > 0);
        po.kind = kinds > 1 ? "mixed" : (po.nShell ? "shell" : (nTshell ? "tshell" : "solid"));
        return po;
    };
    // 요소 묶음의 면 기록 — 솔리드 · 두께 셸은 `solid`, 셸은 `shell`. ei 는 묶음 안 차례. 찌그러진 면 · 면 없는 요소는 고른 파트 것만 센다
    auto collect = [&](const std::vector<const Element*>& els, std::vector<FaceRec>& solid, std::vector<FaceRec>& shell) {
        for (uint32_t i = 0; i < els.size(); ++i) {
            const Element& e = *els[i];
            const bool mine = listed(e.partId);
            const auto& defs = topo::facesOf(e.topoType());
            if (defs.empty()) { if (mine) ++noFaceElems; continue; }
            auto& dst = (e.type == ElementType::QUAD4) ? shell : solid;
            for (size_t fi = 0; fi < defs.size(); ++fi) {
                FaceRec r;
                if (!faceKey(e, defs[fi], r.k)) { if (mine) ++faceDegenerate; continue; }
                r.ei = i;
                r.fi = static_cast<uint8_t>(fi);
                dst.push_back(r);
            }
        }
    };
    auto recLess = [](const FaceRec& a, const FaceRec& b) {
        if (!sameKey(a.k, b.k)) return keyLess(a.k, b.k);
        return a.ei < b.ei;   // 같은 열쇠는 요소 차례(= 파트 · 요소 번호 차례) — 셸 중복은 앞 요소를 남긴다
    };
    // 낸 면 하나를 삼각형으로 — 상한까지만 담고 수는 끝까지 센다(넘으면 아무것도 쓰지 않으니 담을 까닭이 없다)
    auto emitFace = [&](const Element& e, uint8_t fi) {
        faceTriangles(e, topo::facesOf(e.topoType())[fi], [&](int x, int y, int z) {
            if (triTotal < maxTri) tris.push_back({{x, y, z}, e.id});
            ++triTotal;
        });
    };

    if (!c.outerOnly) {
        // ── 파트별 경계면 — 고른 파트만 면 기록을 짓는다(다른 파트는 볼 일이 없다) ──
        for (const auto& [pid, elems] : byPart) {
            if (skipPid.count(pid) || !listed(pid)) continue;
            PartOut po = partHead(pid, elems);
            // 솔리드 · 두께 셸의 면은 파트 안에서 센다 — 한 번만 나오면 낸다. 셸은 제 면을 내되 같은 절점 집합은 하나만 남긴다
            std::vector<FaceRec> solid, shell;
            solid.reserve(po.nSolidLike * 6);
            shell.reserve(po.nShell);
            collect(elems, solid, shell);
            const bool keep = triTotal <= maxTri;   // 넘었으면 세기만 한다(아무것도 쓰지 않으니 열쇠를 모을 까닭이 없다)
            std::vector<std::pair<uint32_t, uint8_t>> em;   // 낼 면 — (요소 차례, 면 차례)
            std::sort(solid.begin(), solid.end(), recLess);
            for (size_t a = 0; a < solid.size();) {
                size_t b = a + 1;
                while (b < solid.size() && sameKey(solid[a].k, solid[b].k)) ++b;
                if (b - a == 1) {
                    em.push_back({solid[a].ei, solid[a].fi});
                    if (keep) emitted.push_back({{solid[a].k[0], solid[a].k[1], solid[a].k[2], solid[a].k[3]}, pid});
                }
                a = b;
            }
            std::vector<FaceRec>().swap(solid);
            std::sort(shell.begin(), shell.end(), recLess);
            for (size_t a = 0; a < shell.size();) {
                size_t b = a + 1;
                while (b < shell.size() && sameKey(shell[a].k, shell[b].k)) ++b;
                em.push_back({shell[a].ei, shell[a].fi});
                if (keep) emitted.push_back({{shell[a].k[0], shell[a].k[1], shell[a].k[2], shell[a].k[3]}, pid});
                shellDup += static_cast<long long>(b - a - 1);
                a = b;
            }
            std::vector<FaceRec>().swap(shell);
            std::sort(em.begin(), em.end());   // 요소 번호 · 면 차례로 낸다(되풀이해도 같은 바이트)
            faceBoundary += static_cast<long long>(em.size());
            po.first = static_cast<size_t>(triTotal);
            for (const auto& f : em) emitFace(*elems[f.first], f.second);
            po.count = static_cast<size_t>(triTotal) - po.first;
            parts.push_back(std::move(po));
        }
    } else {
        // ── 바깥 면 — 덱 전체(뺀 2차 파트 말고)의 면을 한 번에 정렬한다. 요소를 파트 차례로 늘어놓아 낸 면을 요소 차례로 놓으면
        //    삼각형이 파트 차례가 된다. 고르지 않은 파트도 셈에는 든다(바깥은 덱 전체가 정한다) ──
        std::vector<const Element*> els;
        std::vector<std::pair<PartOut, size_t>> spans;   // 고른 파트 — (머리, els 안의 끝)
        size_t nSolidLike = 0, nShell = 0;
        for (const auto& [pid, elems] : byPart) {
            if (skipPid.count(pid)) continue;
            els.insert(els.end(), elems.begin(), elems.end());
            PartOut po = partHead(pid, elems);
            nSolidLike += po.nSolidLike;
            nShell += po.nShell;
            if (listed(pid)) spans.push_back({std::move(po), els.size()});
        }
        std::vector<FaceRec> solid, shell;
        solid.reserve(nSolidLike * 6);
        shell.reserve(nShell);
        collect(els, solid, shell);
        std::sort(solid.begin(), solid.end(), recLess);
        std::sort(shell.begin(), shell.end(), recLess);
        std::vector<std::pair<uint32_t, uint8_t>> em;
        // 솔리드 · 두께 셸 면 — 덱 전체에서 한 번만 나오고 셸이 덮지 않았으면 바깥이다(두 정렬을 나란히 걷는다)
        size_t sp = 0;
        for (size_t a = 0; a < solid.size();) {
            size_t b = a + 1;
            while (b < solid.size() && sameKey(solid[a].k, solid[b].k)) ++b;
            if (b - a == 1) {
                while (sp < shell.size() && keyLess(shell[sp].k, solid[a].k)) ++sp;
                const bool covered = sp < shell.size() && sameKey(shell[sp].k, solid[a].k);
                if (!covered && listed(els[solid[a].ei]->partId)) em.push_back({solid[a].ei, solid[a].fi});
            }
            a = b;
        }
        std::vector<FaceRec>().swap(solid);
        // 셸 — 늘 낸다. 같은 절점 집합은 고른 파트 가운데 앞(파트 번호가 작은) 것 하나만
        for (size_t a = 0; a < shell.size();) {
            size_t b = a + 1;
            while (b < shell.size() && sameKey(shell[a].k, shell[b].k)) ++b;
            bool first = true;
            for (size_t i = a; i < b; ++i) {
                if (!listed(els[shell[i].ei]->partId)) continue;
                if (first) { em.push_back({shell[i].ei, shell[i].fi}); first = false; }
                else ++shellDup;
            }
            a = b;
        }
        std::vector<FaceRec>().swap(shell);
        std::sort(em.begin(), em.end());
        faceBoundary = static_cast<long long>(em.size());
        size_t q = 0;
        for (auto& [po, end] : spans) {
            po.first = static_cast<size_t>(triTotal);
            for (; q < em.size() && em[q].first < end; ++q) emitFace(*els[em[q].first], em[q].second);
            po.count = static_cast<size_t>(triTotal) - po.first;
            parts.push_back(std::move(po));
        }
    }

    if (triTotal > maxTri) {
        console.error("삼각형이 " + std::to_string(triTotal) + "개로 max_triangles " + std::to_string(maxTri) +
                      " 를 넘는다 — 아무것도 쓰지 않는다. " +
                      (c.outerOnly ? "pids 로 파트를 골라 내거나 상한을 올려라."
                                   : "outer_only: true(덱 전체의 바깥만) · pids 로 줄이거나 상한을 올려라."));
        return 1;
    }
    if (tris.empty()) {
        bool anyKept = false;   // 고른 파트 가운데 빼지 않은 것이 있나
        for (const auto& bp : byPart) anyKept = anyKept || (listed(bp.first) && !skipPid.count(bp.first));
        console.error(std::string("낼 삼각형이 없다 — ") +
                      (!anyKept ? "남은 파트가 없다(2차 솔리드 파트를 뺐다)"
                                : (c.outerOnly ? "고른 파트에 바깥 면이 없다(outer_only — 덱 전체의 바깥만 낸다)"
                                               : "면이 모두 찌그러졌다")) +
                      ". 아무것도 쓰지 않는다.");
        return 1;
    }

    // 파트 사이 면 — 같은 열쇠가 다른 파트의 낸 면에도 있다
    long long interfaces = 0;
    std::sort(emitted.begin(), emitted.end(), [](const EmitKey& a, const EmitKey& b) {
        if (!sameKey(a.k, b.k)) return keyLess(a.k, b.k);
        return a.pid < b.pid;
    });
    for (size_t a = 0; a < emitted.size();) {
        size_t b = a + 1;
        while (b < emitted.size() && sameKey(emitted[a].k, emitted[b].k)) ++b;
        if (emitted[a].pid != emitted[b - 1].pid) interfaces += static_cast<long long>(b - a);
        a = b;
    }
    std::vector<EmitKey>().swap(emitted);

    // ── 꼭짓점 — 쓰는 절점만 · 위치는 절점 표(번호 차례)와 나란히 걸어 얻는다 ──
    std::vector<int> uniq;
    uniq.reserve(tris.size() * 3);
    for (const Tri& t : tris) uniq.insert(uniq.end(), t.n, t.n + 3);
    std::sort(uniq.begin(), uniq.end());
    uniq.erase(std::unique(uniq.begin(), uniq.end()), uniq.end());
    uniq.shrink_to_fit();
    const size_t U = uniq.size();
    std::vector<float> upos(3 * U, 0.0f);
    std::vector<char> have(U, 0);
    {
        auto it = mesh.nodes.begin();
        for (size_t r = 0; r < U; ++r) {
            while (it != mesh.nodes.end() && it->first < uniq[r]) ++it;
            if (it == mesh.nodes.end() || it->first != uniq[r]) continue;
            have[r] = 1;
            const Vector3D& p = it->second.position;
            upos[3 * r] = static_cast<float>(p.x);
            upos[3 * r + 1] = static_cast<float>(p.y);
            upos[3 * r + 2] = static_cast<float>(p.z);
        }
    }
    auto rank = [&](int id) { return static_cast<size_t>(std::lower_bound(uniq.begin(), uniq.end(), id) - uniq.begin()); };
    if (std::find(have.begin(), have.end(), 0) != have.end()) {
        // `*NODE` 에 없는 절점을 쓰는 삼각형은 뺀다 — 파트 구간을 다시 잰다
        long long dropped = 0;
        size_t w = 0;
        for (auto& po : parts) {
            const size_t f = po.first, n = po.count;
            po.first = w;
            for (size_t i = f; i < f + n; ++i) {
                const Tri& t = tris[i];
                if (have[rank(t.n[0])] && have[rank(t.n[1])] && have[rank(t.n[2])]) tris[w++] = t;
                else ++dropped;
            }
            po.count = w - po.first;
        }
        tris.resize(w);
        const std::string n = "`*NODE` 에 없는 절점을 쓰는 삼각형 " + std::to_string(dropped) + "개를 뺐다";
        console.warning(n);
        notes.push_back(n);
        if (tris.empty()) {
            console.error("낼 삼각형이 없다 — 모두 없는 절점을 쓴다. 아무것도 쓰지 않는다.");
            return 1;
        }
    }
    const uint32_t NONE = 0xFFFFFFFFu;
    std::vector<uint32_t> vid(U, NONE), vNode, idx(tris.size() * 3);
    std::vector<float> vPos;
    vNode.reserve(U);
    vPos.reserve(3 * U);
    for (size_t i = 0; i < tris.size(); ++i) {
        for (int k = 0; k < 3; ++k) {
            const size_t r = rank(tris[i].n[k]);
            if (vid[r] == NONE) {
                vid[r] = static_cast<uint32_t>(vNode.size());
                vNode.push_back(static_cast<uint32_t>(uniq[r]));
                vPos.insert(vPos.end(), &upos[3 * r], &upos[3 * r] + 3);
            }
            idx[3 * i + k] = vid[r];
        }
    }
    std::vector<int>().swap(uniq);
    std::vector<float>().swap(upos);
    Box all;
    for (auto& po : parts) {
        for (size_t i = po.first; i < po.first + po.count; ++i)
            for (int k = 0; k < 3; ++k) po.box.add(&vPos[3 * idx[3 * i + k]]);
        if (po.box.any) {
            all.add(po.box.mn);
            all.add(po.box.mx);
        }
    }

    // ── 면이 없는 요소 · 알림 ──
    const LineScan ls = countLineElements(c.model);
    const long long lineElems = ls.total + noFaceElems;
    if (!ls.error.empty()) notes.push_back("줄 · 점 요소를 세지 못했다(닫힘을 못 읽었다): " + ls.error);
    if (lineElems > 0) {
        std::string n = "면이 없는 줄 · 점 요소 " + std::to_string(lineElems) + "개는 세기만 했다" +
                        (c.hasPids ? std::string("(덱 전체 수 — pids 와 무관)") : std::string()) + " —";
        for (const auto& kv : ls.byKeyword) n += " " + kv.first + " " + std::to_string(kv.second);
        if (noFaceElems > 0) n += " · 면 표가 없는 요소 " + std::to_string(noFaceElems);
        notes.push_back(n);
    }
    if (!ls.unsure.empty()) {
        std::string n = "카드 줄 수를 확정할 수 없어 세지 못한 요소 키워드:";
        for (const auto& k : ls.unsure) n += " " + k;
        notes.push_back(n);
    }
    if (shellDup > 0)
        notes.push_back(c.outerOnly ? "절점이 같은 셸 " + std::to_string(shellDup) + "개는 하나만 냈다(파트를 가리지 않는다 — 파트 번호가 작은 쪽)"
                                    : "같은 파트 안에서 절점이 같은 셸 " + std::to_string(shellDup) + "개는 하나만 냈다");

    // ── 쓰기 — 다 만든 뒤에만 연다. 하나라도 실패하면 둘 다 지운다(반쪽 산출을 남기지 않는다) ──
    const uint32_t V = static_cast<uint32_t>(vNode.size());
    const uint32_t T = static_cast<uint32_t>(tris.size());
    const uint32_t P = static_cast<uint32_t>(parts.size());
    const unsigned long long binBytes = 20ull + 16ull * V + 16ull * T;
    auto dropBoth = [&]() {
        std::remove(binPath.c_str());
        std::remove(jsonPath.c_str());
    };
    {
        std::ofstream b(binPath, std::ios::binary);
        if (!b.is_open()) { console.error("Cannot write: " + binPath); return 1; }
        const uint32_t hdr[4] = {1u, V, T, P};
        b.write("KRSM", 4);
        b.write(reinterpret_cast<const char*>(hdr), sizeof(hdr));
        b.write(reinterpret_cast<const char*>(vPos.data()), static_cast<std::streamsize>(vPos.size() * sizeof(float)));
        b.write(reinterpret_cast<const char*>(vNode.data()), static_cast<std::streamsize>(vNode.size() * sizeof(uint32_t)));
        b.write(reinterpret_cast<const char*>(idx.data()), static_cast<std::streamsize>(idx.size() * sizeof(uint32_t)));
        std::vector<uint32_t> eids(T);
        for (size_t i = 0; i < tris.size(); ++i) eids[i] = static_cast<uint32_t>(tris[i].eid);
        b.write(reinterpret_cast<const char*>(eids.data()), static_cast<std::streamsize>(eids.size() * sizeof(uint32_t)));
        if (std::string why; !KooRemapper::deck_write::finish(b, binPath, &why)) {
            console.error("바이너리 쓰기가 멈췄다: " + why);
            std::remove(binPath.c_str());
            return 1;
        }
    }

    int nameNotUtf8 = 0;   // 파일 이름 · 까닭 글 — 바꿨는지는 따로 적지 않는다(파트 제목만 센다)
    std::string j;
    j += "{\n";
    j += "  \"format\": \"KRSM\",\n";
    j += "  \"version\": 1,\n";
    j += std::string("  \"mode\": \"") + (c.outerOnly ? "outer" : "part_boundary") + "\",\n";
    auto intList = [](const auto& v) {
        std::string o = "[";
        bool firstItem = true;
        for (int x : v) {
            o += (firstItem ? "" : ", ") + std::to_string(x);
            firstItem = false;
        }
        return o + "]";
    };
    j += "  \"pids_filter\": " + (c.hasPids ? intList(c.pids) : std::string("null")) + ",\n";
    j += "  \"pids_missing\": " + intList(pidsMissing) + ",\n";
    j += "  \"model\": " + jtext(Platform::getFilename(c.model), nameNotUtf8) + ",\n";
    j += "  \"bin\": " + jtext(Platform::getFilename(binPath), nameNotUtf8) + ",\n";
    j += "  \"bin_bytes\": " + std::to_string(binBytes) + ",\n";
    j += "  \"n_vertices\": " + std::to_string(V) + ",\n";
    j += "  \"n_triangles\": " + std::to_string(T) + ",\n";
    j += "  \"bbox_min\": " + jvec(all.mn) + ",\n";
    j += "  \"bbox_max\": " + jvec(all.mx) + ",\n";
    j += "  \"parts\": [";
    int partTitleNotUtf8 = 0;
    for (size_t i = 0; i < parts.size(); ++i) {
        const PartOut& po = parts[i];
        j += (i ? ",\n    " : "\n    ");
        j += "{\"pid\": " + std::to_string(po.pid) + ", \"title\": " + jtext(po.title, partTitleNotUtf8) +
             ", \"kind\": \"" + po.kind + "\", \"n_elements\": " + std::to_string(po.nElements) +
             ", \"first_triangle\": " + std::to_string(po.first) + ", \"triangle_count\": " + std::to_string(po.count) +
             ", \"bbox_min\": " + (po.box.any ? jvec(po.box.mn) : std::string("null")) +
             ", \"bbox_max\": " + (po.box.any ? jvec(po.box.mx) : std::string("null")) + "}";
    }
    j += parts.empty() ? "],\n" : "\n  ],\n";
    j += "  \"faces\": {\"part_boundary\": " + std::to_string(faceBoundary) + ", \"interfaces\": " +
         std::to_string(interfaces) + ", \"degenerate\": " + std::to_string(faceDegenerate) + "},\n";
    j += "  \"skipped\": {\"line_elements\": " + std::to_string(lineElems) + ", \"second_order_pids\": " + intList(skipShown);
    j += ", \"second_order_reason\": " + (why2nd.empty() ? std::string("null") : jtext(why2nd, nameNotUtf8)) + "},\n";
    if (partTitleNotUtf8 > 0)
        notes.push_back("제목이 UTF-8 이 아닌 파트 " + std::to_string(partTitleNotUtf8) +
                        "개 — 비 ASCII 바이트를 ? 로 바꿨다(덱이 CP949 일 수 있다)");
    j += "  \"notes\": [";
    for (size_t i = 0; i < notes.size(); ++i) {
        j += (i ? ",\n    " : "\n    ") + jtext(notes[i], nameNotUtf8);
    }
    j += notes.empty() ? "]\n" : "\n  ]\n";
    j += "}\n";
    {
        std::ofstream jf(jsonPath, std::ios::binary);
        if (!jf.is_open()) { console.error("Cannot write: " + jsonPath); dropBoth(); return 1; }
        jf.write(j.data(), static_cast<std::streamsize>(j.size()));
        if (std::string why; !KooRemapper::deck_write::finish(jf, jsonPath, &why)) {
            console.error("JSON 쓰기가 멈췄다: " + why);
            dropBoth();
            return 1;
        }
    }

    console.keyValue("Mode", c.outerOnly ? "outer (덱 전체의 바깥 면)" : "part_boundary (파트별 경계면)");
    if (c.hasPids) {
        console.keyValue("pids", intList(c.pids) + (pidsMissing.empty() ? "" : "  (요소가 없는 번호 " + intList(pidsMissing) + ")"));
    }
    console.keyValue("Parts", std::to_string(P) + (skipShown.empty() ? "" : "  (2차 솔리드 파트 " +
                     std::to_string(skipShown.size()) + "개를 뺐다)"));
    console.keyValue("Elements", std::to_string(mesh.elements.size()));
    console.keyValue("Faces emitted / interfaces", std::to_string(faceBoundary) + " / " + std::to_string(interfaces));
    console.keyValue("Degenerate faces skipped", std::to_string(faceDegenerate));
    console.keyValue("Triangles / vertices", std::to_string(T) + " / " + std::to_string(V));
    console.keyValue("Line/point elements (not drawn)", std::to_string(lineElems));
    {
        char bb[64];
        std::snprintf(bb, sizeof(bb), "%.2f MB", static_cast<double>(binBytes) / 1048576.0);
        console.keyValue("BIN size", bb);
    }
    console.info("단위: 알 수 없다 — LS-DYNA 덱은 단위를 담지 않는다.");
    console.success("Wrote: " + binPath);
    console.success("Wrote: " + jsonPath);
    return 0;
}
