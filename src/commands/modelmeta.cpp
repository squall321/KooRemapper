// K파일 구조화 메타 추출 — 파트별 자유표면적/부피/정사영·재료(모델+DB)·접촉 connectivity JSON
//
// 출력 <output>_modelmeta.json 구조:
//   model: {file, nodes, elements, parts, bbox, duplicate_parts: [PID — 파트 카드 둘 이상이 정의한 번호], …,
//           include_closure: {complete, depth_cut, names: [{name, file, line, found, what, why}], not_followed: [{keyword, name, file, line}]}}
//     (include_closure — 2026-12-12 · 사용자 결정 Q4 · 플랫폼 업로드 메타 meta.includes 의 정본)
//   parts: [{pid, title, elem_class, n_elems, bbox, area_ext, volume,
//            proj: {x,y,z}, material: {mid, kfile:{...}, db:{...}, match_basis}}]
//   connectivity: {contact_edges: [{a,b,a_title,b_title,contact,type,title,fs,shloff}],
//                  single_surface: [{contact,cid,type,title,pids,fs,shloff}], shloff_read, geometric_edges (detect: true)}
//     (shloff — 선택 카드 G 의 셸 접촉면. 0 이면 칸이 없고 모르면 null. shloff_read 가 없는 메타는 이 칸을 읽지 않은 예전 판의 것이다 · 2026-12-26)
//
// 관례:
//   - 솔리드 파트: 자유면(공유 1회 면) 기준 외부 표면적, 정사영 = sum(area*|n·e|)/2
//     (닫힌 표면 왕복 상쇄). 부피 = 면-중심 피라미드 분해(와인딩 무관 |dot| 합).
//   - 쉘 파트: 요소면 단면 기준(단측), 정사영 /2 없음, 부피 0.
#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙(들여 쓴 `*` 줄은 데이터 · 3차 6판)
#include "parser/IncludeClosure.h"   // 인클루드 닫힘 — 정본
#include "parser/DeckWriter.h"   // 쓰기 실패를 공용 기록에(3차 4판 L-18)
#include "parser/ElementCardLayout.h"   // 칸 폭 · compositePlies(층 카드)
#include "parser/PartCards.h"     // 재질 밀도 · 층 파트(*PART_COMPOSITE)
#include "parser/MaterialIds.h"   // 한 키워드 아래 쌓인 재질까지 가르는 묶음 셈
#include "parser/CaseScope.h"     // 케이스(*CASE)마다 읽히는 카드
#include "parser/GridCardWalk.h"   // 셸 요소 두께(*ELEMENT_SHELL_THICKNESS · _BETA · _MCID · _COMPOSITE)
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "modelmeta.h"
#include "contact_helpers.h"
#include "deck_run.h"            // 해석 설정(종료 시간 · 시간 간격 · 초기 속도 — JSON 의 model.run 칸)
#include "deck_recipe.h"          // 레시피 덱 반쪽(DF-RL3 · 사용자 결정 12-19 물음 3 — modelmeta JSON 의 modeling_recipe 칸 · 이름은 검토 Q7)
#include "assembly/MergeMaterial.h"    // elasticCard — 재질마다의 E · PR 칸을 아는가
#include "assembly/ModelAssembler.h"   // sectionDefinitionLines — 번호 커서와 같은 섹션 묶음 셈(레시피가 쓴다)
#include "cli/ConsoleOutput.h"
#include "cli/Version.h"          // 레시피 source.deck_by 의 판
#include "parser/KFileReader.h"
#include "core/Mesh.h"
#include "core/Element.h"
#include "util/FigureSvg.h"      // secondOrderSolidPids — 세 그림 op 과 **같은 판정**
#include "util/MidNodeOrder.h"   // 10 절점 사면체의 중간절점 차례 경고
#include "util/RelPath.h"        // relpathOf — include_closure 의 적힌 파일(주 덱 폴더 기준)
#include "util/Sha256.h"         // 레시피 deck_sha256 — 덱 닫힘 지문의 재료
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)

#include <cstring>
#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

#ifdef __linux__
#include <unistd.h>
#include <limits.h>
#endif

using KooRemapper::ConsoleOutput;

namespace {

// ── 소도구 ───────────────────────────────────────────────────────────────────

std::string mm_trim(const std::string& s) {
    size_t a = s.find_first_not_of(" \t\r\n");
    if (a == std::string::npos) return "";
    size_t b = s.find_last_not_of(" \t\r\n");
    return s.substr(a, b - a + 1);
}

std::string mm_lower(std::string s) {
    for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}

// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
std::string mm_unquote(const std::string& s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}

// UTF-8 한 글자의 바이트 수 — s[i] 에서 유효한 UTF-8 열(겹친 꼴 · 서로게이트 · U+10FFFF 넘음 · 잘린 열은 아니다)이 시작하면 그 길이, 아니면 0
static size_t mm_utf8Len(const std::string& s, size_t i) {
    const unsigned char c = static_cast<unsigned char>(s[i]);
    size_t n = 0;
    unsigned cp = 0;
    if (c >= 0xC2 && c <= 0xDF) { n = 2; cp = c & 0x1Fu; }
    else if (c >= 0xE0 && c <= 0xEF) { n = 3; cp = c & 0x0Fu; }
    else if (c >= 0xF0 && c <= 0xF4) { n = 4; cp = c & 0x07u; }
    else return 0;
    if (i + n > s.size()) return 0;
    for (size_t k = 1; k < n; ++k) {
        const unsigned char d = static_cast<unsigned char>(s[i + k]);
        if ((d & 0xC0u) != 0x80u) return 0;
        cp = (cp << 6) | (d & 0x3Fu);
    }
    if ((n == 3 && cp < 0x800) || (n == 4 && (cp < 0x10000 || cp > 0x10FFFF)) || (cp >= 0xD800 && cp <= 0xDFFF)) return 0;
    return n;
}

// ★JSON 글자 — 늘 유효한 UTF-8 JSON 을 낸다(2026-12-14 · 11차 검토 D3). 덱 글자(파트 제목 · *INCLUDE 이름 · 경로)는 cp949 같은 비 UTF-8
//   바이트일 수 있다 — 글자열 전체가 유효한 UTF-8 이면 그대로 두고, 아니면 0x80 이상 바이트를 모두 바이트 값 그대로의 `\u00XX`(latin-1 꼴)로
//   낸다. U+FFFD 로 바꾸면 원래 바이트를 잃는다 — latin-1 꼴이면 받는 쪽이 그 글자열을 latin-1 로 되돌려 원래 바이트를 얻고(cp949 로 다시 읽기 …)
//   플랫폼 Python 훑기가 덱을 latin-1 로 1:1 읽는 것과 같은 꼴이다. 바이트마다 가르지 않고 글자열째 정하는 까닭 — cp949 두 바이트가 우연히
//   유효한 UTF-8 열이 되기도 해(「한글」 의 D1 B1 = U+0471) 섞으면 되돌릴 수 없다. 예전엔 바이트를 그대로 실어 cp949 *INCLUDE 이름 · 파트 제목이
//   든 덱의 JSON 이 UTF-8 이 아니어서 플랫폼(kfile_modelmeta 의 json.loads)이 modelmeta 를 통째로 잃었다
std::string mm_jsonEsc(const std::string& s) {
    bool utf8 = true;
    for (size_t i = 0; i < s.size() && utf8; ++i) {
        if (static_cast<unsigned char>(s[i]) < 0x80) continue;
        const size_t n = mm_utf8Len(s, i);
        if (n == 0) utf8 = false;
        else i += n - 1;
    }
    std::string out;
    out.reserve(s.size() + 8);
    for (size_t i = 0; i < s.size(); ++i) {
        const char c = s[i];
        switch (c) {
            case '"':  out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': break;
            case '\t': out += "\\t"; break;
            default: {
                const unsigned char u = static_cast<unsigned char>(c);
                if (u < 0x20) break;   // skip control
                if (u < 0x80 || utf8) { out += c; break; }
                char buf[8];
                std::snprintf(buf, sizeof(buf), "\\u%04x", static_cast<unsigned>(u));
                out += buf;
            }
        }
    }
    return out;
}

std::string mm_dirOf(const std::string& path) {
    size_t p = path.find_last_of("/\\");
    return (p == std::string::npos) ? std::string(".") : path.substr(0, p);
}

// ── 설정 ─────────────────────────────────────────────────────────────────────

struct MmConfig {
    std::string model;
    std::string output;        // 접두 (기본: model 확장자 제거)
    bool detect = false;       // 기하학적 접촉쌍 탐지 병기
    double gapTol = 0.1;
    double normalAngleDeg = 45.0;
    std::string materialDb;    // 비우면 exe 옆 materials/material_db.json 시도
    bool dbMidFallback = false; // MID 일치 폴백 — 로컬 MID가 DB 번호와 우연 충돌하므로 opt-in
    int maxEdges = 2000;       // connectivity 폭주 상한
};

bool mm_parseConfig(const std::string& path, MmConfig& cfg, ConsoleOutput& console) {
    KooRemapper::YamlIn f(path);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) {
        console.error(f.error().empty() ? "[modelmeta] Cannot open config: " + path : "[modelmeta] " + f.error());
        return false;
    }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard keyGuard("modelmeta", {"model", "output", "detect", "gap_tol", "normal_angle", "material_db",
                                                     "db_mid_fallback", "max_edges"});
    std::string line;
    while (std::getline(f, line)) {
        std::string s = mm_trim(line);
        if (s.empty() || s[0] == '#') continue;
        size_t c = s.find(':');
        if (c == std::string::npos) continue;
        std::string key = mm_trim(s.substr(0, c));
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
        // 예전엔 값 어디에 있든 따옴표 한 짝에 상태가 뒤집혀("it's_meta   # note" 의 ') 주석이 값에 남았고,
        // 공백 없이 붙은 #('run#2.k')도 잘랐다
        std::string val = mm_unquote(mm_trim(KooRemapper::yamlStripComment(s.substr(c + 1))));
        if (key == "model") cfg.model = val;
        else if (key == "output") cfg.output = val;
        else if (key == "detect") cfg.detect = KooRemapper::yamlBool(key, val, cfg.detect);
        // 수 칸은 값 전체가 수일 때만(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1 · 예전엔 atof · atoi 가 앞머리 수만
        //   읽고 수가 아니면 0 으로 돌았다 — 「gap_tol: abc」 가 틈 0 으로 rc 0)
        else if (key == "gap_tol") cfg.gapTol = KooRemapper::yamlReal("gap_tol", val);
        else if (key == "normal_angle") cfg.normalAngleDeg = KooRemapper::yamlReal("normal_angle", val);
        else if (key == "material_db") cfg.materialDb = val;
        else if (key == "db_mid_fallback") cfg.dbMidFallback = KooRemapper::yamlBool(key, val, cfg.dbMidFallback);
        else if (key == "max_edges") cfg.maxEdges = KooRemapper::yamlInt("max_edges", val);
    }
    if (cfg.model.empty()) {
        console.error("[modelmeta] 'model' is required");
        return false;
    }
    // 상대경로는 config 기준으로 해석 (matdb 관례)
    std::string base = mm_dirOf(path);
    auto resolve = [&](std::string& p) {
        if (!p.empty() && p[0] != '/' && !(p.size() > 1 && p[1] == ':'))
            p = base + "/" + p;
    };
    resolve(cfg.model);
    if (!cfg.materialDb.empty()) resolve(cfg.materialDb);
    if (cfg.output.empty()) {
        std::string m = cfg.model;
        size_t dot = m.find_last_of('.');
        cfg.output = (dot == std::string::npos) ? m : m.substr(0, dot);
    } else {
        resolve(cfg.output);
    }
    return true;
}

// ── 원시 라인 수집 — 인클루드 닫힘을 LS-DYNA 가 읽는 차례대로 펼친다 ─────────────────
//
// ⚠ 예전 구현은 **한 단계만** 따라가고 `*INCLUDE_*` 를 전부 맨 `*INCLUDE` 처럼 읽었다 —
//   `*INCLUDE_PATH` 의 디렉터리 이름을 파일로 열려 하고(조용히 실패), `*INCLUDE_TRANSFORM` 파일을
//   **ID 오프셋 없이** 읽어 그 안의 PID·MID·SID 를 그럴듯하게 틀린 값으로 셌다(이 산출은 DataHub
//   적재로 나간다). 인클루드 파일의 `*END` 뒤까지 읽었고, 못 연 파일은 말하지 않았다.
//   지금은 정본(`include_closure`)을 쓴다 — 중첩 · 파일별 `*END` · 주 덱 폴더 기준 ·
//   맨 `*INCLUDE` 가 아닌 것은 **따라가지 않고** `blind` 로 돌려준다(호출자가 경고한다).
struct MmLines {
    std::vector<std::string> lines;      // 펼친 줄
    std::vector<KooRemapper::IncludedLines> included;   // 그 줄에서 끌어온 파일의 자리(케이스 판정)
    std::vector<std::string> blind;      // 못 본 인클루드 — 사람이 읽을 문장
    // ★닫힘의 이름 표(사용자 결정 Q4 · 2026-12-12) — JSON 의 include_closure 칸이 된다(플랫폼 업로드 메타 meta.includes 의 정본). 파일 내용은
    //   들지 않는다(펼친 줄이 이미 있다)
    std::vector<KooRemapper::include_closure::NameRef> refs;
    std::vector<KooRemapper::include_closure::Unresolved> unresolved;
    std::vector<KooRemapper::include_closure::NotFollowed> notFollowed;
    bool depthCut = false;
    bool complete = true;
    // 레시피 deck_sha256(덱 닫힘 지문 · 포털 계약 §1)의 재료 — 주 덱 이름 · 바이트 sha256 · 인클루드(주 덱 폴더 기준 상대 경로 · 바이트 sha256 · 읽는 차례)
    std::string mainSha;
    std::vector<KooRemapper::recipe::ClosureFile> closureFiles;
};

MmLines mm_collectLines(const std::string& modelPath) {
    MmLines out;
    std::vector<std::string> mainLines;
    std::ifstream f(modelPath);
    if (!f.is_open()) return out;
    std::string line;
    while (std::getline(f, line)) mainLines.push_back(line);
    auto fileSha = [](const std::string& p, std::string& out) {
        std::ifstream b(p, std::ios::binary);
        if (!b.is_open()) return false;
        std::ostringstream ss;
        ss << b.rdbuf();
        out = KooRemapper::util::sha256Hex(ss.str());
        return true;
    };
    fileSha(modelPath, out.mainSha);
    // 제 `*KEYWORD` 로 폭이 주 덱과 다른 인클루드는 키워드 줄마다 폭 부호를 달아 받는다(2026-12-26 — 예전엔 주 덱의 폭으로 읽어 그 파트의 제목 · MID · 질량이 비었다)
    const auto c = KooRemapper::include_closure::readScan(modelPath, mainLines);
    for (const auto& cf : c.files) {
        KooRemapper::recipe::ClosureFile e;
        e.relpath = KooRemapper::util::relpathOf(cf.path, mm_dirOf(modelPath));
        if (!fileSha(cf.path, e.sha256)) out.mainSha.clear();   // 못 연 파일 — 지문을 지어내지 않는다(null)
        out.closureFiles.push_back(e);
    }
    out.lines = KooRemapper::include_closure::flatten(mainLines, modelPath, c, &out.included);
    out.refs = c.refs;
    out.unresolved = c.unresolved;
    out.notFollowed = c.notFollowed;
    out.depthCut = c.depthCut;
    out.complete = c.complete();
    for (const auto& u : c.unresolved)
        out.blind.push_back(u.file + ":" + std::to_string(u.line) + " 의 *INCLUDE '" + u.name + "' — " + u.why);
    for (const auto& n : c.notFollowed)
        out.blind.push_back(n.file + ":" + std::to_string(n.line) + " 의 " + n.keyword +
                            (n.name.empty() ? "" : " '" + n.name + "'") + " — 따라가지 않았다(ID 오프셋 등)");
    if (c.depthCut) out.blind.push_back("인클루드 깊이 상한에 걸려 더 따라가지 않았다");
    return out;
}

// ── 기하 ─────────────────────────────────────────────────────────────────────

struct V3 { double x = 0, y = 0, z = 0; };

V3 mm_sub(const V3& a, const V3& b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
V3 mm_cross(const V3& a, const V3& b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
double mm_dot(const V3& a, const V3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }

bool mm_nodePos(const KooRemapper::Mesh& mesh, int nid, V3& out) {
    const auto* nd = mesh.getNode(nid);
    if (!nd) return false;
    out = {nd->position.x, nd->position.y, nd->position.z};
    return true;
}

// 면(tri/quad)을 삼각형으로 분해해 (면적벡터 합, 중심) 반환. 면적 = |면적벡터 합| 아님에
// 주의 — 평면 면에서만 일치. 면적 스칼라는 삼각형 면적 합으로 별도 계산한다 — 사각은 면 중심 4 분할이다(2026-12-23 · 부피와
// 같은 까닭: 대각 2 분할은 굽은 면에서 어느 절점부터 적혔는지에 따라 값이 갈린다).
struct MmFaceGeom {
    double area = 0;      // 삼각형 면적 합
    V3 areaVec;           // 면적벡터(방향 포함) 합
    V3 centroid;
    int nVerts = 0;
};

bool mm_faceGeom(const KooRemapper::Mesh& mesh, const std::array<int, 4>& f, MmFaceGeom& out) {
    bool isTri = (f[3] == f[2] || f[3] == 0);
    int n = isTri ? 3 : 4;
    V3 v[4];
    for (int k = 0; k < n; ++k)
        if (!mm_nodePos(mesh, f[k], v[k])) return false;
    // 중복 노드로 실질 삼각형/선분인 quad 처리: 삼각형 분해가 자연 흡수(면적 0)
    out = MmFaceGeom{};
    out.nVerts = n;
    for (int k = 0; k < n; ++k) {
        out.centroid.x += v[k].x; out.centroid.y += v[k].y; out.centroid.z += v[k].z;
    }
    out.centroid.x /= n; out.centroid.y /= n; out.centroid.z /= n;
    int ntri = (n == 3) ? 1 : 2;
    for (int t = 0; t < ntri; ++t) {
        const V3& a = v[0];
        const V3& b = v[t + 1];
        const V3& c = v[t + 2];
        V3 av = mm_cross(mm_sub(b, a), mm_sub(c, a));
        out.areaVec.x += 0.5 * av.x; out.areaVec.y += 0.5 * av.y; out.areaVec.z += 0.5 * av.z;
        if (n == 3) out.area += 0.5 * std::sqrt(mm_dot(av, av));
    }
    for (int k = 0; n == 4 && k < 4; ++k) {
        const V3 av = mm_cross(mm_sub(v[k], out.centroid), mm_sub(v[(k + 1) % 4], out.centroid));
        out.area += 0.5 * std::sqrt(mm_dot(av, av));
    }
    return true;
}

// LS-DYNA 가 셸 질량에 쓰는 넓이 — 면적벡터(½ d13×d24)를 네 코너의 법선에 정사영한 값의 평균. 평평한 볼록 사각과 삼각은 넓이 그대로다.
// 매뉴얼에 식이 없어 굽은 셸이 든 성형 덱 넷(ELFORM 16 · 굽은 요소 90 ~ 824 / 1840)의 d3hsp 파트 질량으로 찾았다 — 넷 다 여섯 자리가 같다.
// ½|d13×d24| 는 +0.09 ~ +8.5 %, 면 중심 4 분할은 +0.12 ~ +14 % 였다. 다른 ELFORM 은 굽은 덱이 없어 재지 못했다.
double mm_shellMassArea(const KooRemapper::Mesh& mesh, const std::array<int, 4>& f, const MmFaceGeom& fg) {
    if (fg.nVerts != 4) return fg.area;
    V3 v[4];
    for (int k = 0; k < 4; ++k)
        if (!mm_nodePos(mesh, f[k], v[k])) return 0.0;
    double sum = 0;
    for (int k = 0; k < 4; ++k) {
        const V3 nv = mm_cross(mm_sub(v[(k + 1) % 4], v[k]), mm_sub(v[(k + 3) % 4], v[k]));
        const double len = std::sqrt(mm_dot(nv, nv));
        sum += len > 0 ? mm_dot(fg.areaVec, nv) / len : std::sqrt(mm_dot(fg.areaVec, fg.areaVec));   // 두 절점이 한 자리면 그 코너엔 법선이 없다
    }
    return 0.25 * sum;
}

// 요소 부피 — 셀 중심 피라미드 분해(각 삼각형 피라미드 |부호부피| 합; 와인딩 무관).
// HEX8/PENTA6/TET4/HEX20/TET10(코너 절점) 공통.
//
// ★사변형 면은 **면중심 4분할**로 쪼갠다 — `v0-v2` 대각 2분할이 아니다.
//
// 왜 (실측 2026-10-06). 대각 2분할은 **면 표의 시작 꼭짓점에 값이 매달린다** — 비평면 면에서
// 어느 대각으로 자르느냐로 부피가 달라진다. 그래서 위상 표를 손댈 때마다 이 숫자가 흔들렸다
// (실제로 한 번 흔들려 `examples/bendtwist/bendtwist_bent.k` 가 31200.37 → 31995.26 이 됐다).
// 면중심 4분할은 **시작점과 무관**하고, 게다가 삼선형 육면체의 **정확한** 부피가 된다.
//
//   같은 덱 250 요소 · 8점 가우스 적분을 참값으로 두고 재면
//     대각 2분할   31200.367738   오차 **+0.1338 %**
//     면중심 4분할 31158.686789   오차 **-0.0000 %**   ← 참값과 같다
//     시작점을 돌려도 31158.686789 로 **같다**
double mm_elementVolume(const KooRemapper::Mesh& mesh, const KooRemapper::Element& elem) {
    // 셀 중심
    V3 cc; int nc = 0;
    std::set<int> seen;
    for (int nid : elem.nodeIds) {
        if (nid == 0 || seen.count(nid)) continue;
        seen.insert(nid);
        V3 p;
        if (!mm_nodePos(mesh, nid, p)) return 0;
        cc.x += p.x; cc.y += p.y; cc.z += p.z; ++nc;
    }
    if (nc < 4) return 0;
    cc.x /= nc; cc.y /= nc; cc.z /= nc;

    double vol = 0;
    for (int fi : elem.getValidFaceIndices()) {
        auto f = elem.getFaceNodeIds(fi);
        bool isTri = (f[3] == f[2] || f[3] == 0);
        int n = isTri ? 3 : 4;
        V3 v[4];
        bool ok = true;
        for (int k = 0; k < n; ++k)
            if (!mm_nodePos(mesh, f[k], v[k])) { ok = false; break; }
        if (!ok) continue;
        if (n == 3) {
            V3 a = mm_sub(v[0], cc), b = mm_sub(v[1], cc), c = mm_sub(v[2], cc);
            vol += std::fabs(mm_dot(mm_cross(a, b), c)) / 6.0;
        } else {
            const V3 fc = {(v[0].x + v[1].x + v[2].x + v[3].x) / 4.0,
                           (v[0].y + v[1].y + v[2].y + v[3].y) / 4.0,
                           (v[0].z + v[1].z + v[2].z + v[3].z) / 4.0};
            const V3 h = mm_sub(fc, cc);
            for (int k = 0; k < 4; ++k) {
                V3 a = mm_sub(v[k], cc), b = mm_sub(v[(k + 1) % 4], cc);
                vol += std::fabs(mm_dot(mm_cross(a, b), h)) / 6.0;
            }
        }
    }
    return vol;
}

// ── 재료 메타 ────────────────────────────────────────────────────────────────

struct MmMatKfile {
    std::string keyword;   // *MAT_... 키워드 (raw 스캔)
    std::string title;     // *MAT_..._TITLE 제목
    // KFileReader 구조 파싱 (5종만)
    bool parsed = false;
    double E = 0, nu = 0, rho = 0, sigy = 0;
    std::vector<std::string> cards;   // 카드마다 칸의 값(첫 카드의 MID 는 뺀다) — 위 넷에 안 드는 칸(직교 강성 · 감쇠 …)이 바뀐 것을 덱 비교가 안다
};

// 재질 카드 한 줄의 값 — 칸 폭과 적는 꼴(1.0 · 1.000E+00)이 달라도 같은 값이면 같은 글이다. 빈 칸은 0 이고 뒤의 0 은 버린다
std::string mm_cardValues(const std::string& line, int width, bool first) {
    const auto f = KooRemapper::deckscan::cardFields(line, width);
    std::string out, zeros;
    for (size_t k = first ? 1 : 0; k < f.size(); ++k) {
        std::string v = mm_lower(f[k]);
        double d = 0;
        if (KooRemapper::cards::wholeReal(v, d)) {
            char b[32];
            std::snprintf(b, sizeof(b), "%.7g", d == 0 ? 0.0 : d);
            v = b;
        }
        if (v.empty() || v == "0") { zeros += "0,"; continue; }
        out += zeros + v + ",";
        zeros.clear();
    }
    if (!out.empty()) out.pop_back();
    return out;
}

// raw 라인에서 MID → {keyword, title, cards} 수집 — 한 키워드 아래 쌓인 재질도 하나하나(공용 묶음 셈 · 2026-12-26. 예전엔 블록의 첫 MID 만 보고 뒤 재질의 줄을 그
// 재질의 cards 에 이어 붙였다). *MAT_NONLOCAL 의 첫 칸은 재질 번호가 아니다
std::map<int, MmMatKfile> mm_scanMatCards(const std::vector<std::string>& lines) {
    std::map<int, MmMatKfile> out;
    for (const auto& b : KooRemapper::matids::scan(lines).blocks) {
        const std::string kw = KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(lines[b.keyword]));
        if (kw.rfind("*MAT_NONLOCAL", 0) == 0) continue;
        auto sets = b.sets;
        if (sets.empty()) {   // 칸에 맞춰 쓰지 않은 카드 · 빈 줄로 시작하는 블록 — 묶음 셈은 MID 를 못 읽는다. 예전처럼 첫 낱말을 MID 로 본다
            KooRemapper::matids::Set s;
            size_t i = b.keyword + 1;
            auto data = [&]() { while (i < b.end && !KooRemapper::deckscan::isDataLine(lines[i])) ++i; return i; };
            s.first = s.card1 = data();
            if (kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0) { ++i; s.card1 = data(); }
            s.last = b.end - 1;
            std::string mid;
            if (s.card1 < b.end) std::istringstream(lines[s.card1]) >> mid;
            if (!mid.empty() && mid.size() < 10 && mid.find_first_not_of("0123456789") == std::string::npos) s.mid = std::stoi(mid);
            if (s.mid > 0) sets.push_back(s);
        }
        for (const auto& s : sets) {
            MmMatKfile e;   // 같은 MID 를 다시 정의하면 뒤 것 — 제목만 뒤 것이 비면 앞 것을 둔다
            e.keyword = mm_trim(lines[b.keyword]);
            // 띄어 쓴 폭 부호(`*MAT_ELASTIC +`)는 이름이 아니다 — 폭이 다른 인클루드를 받을 때 단 것도 여기서 뗀다
            if (const size_t n = e.keyword.size(); n > 2 && e.keyword[n - 2] == ' ' && std::strchr("+-%", e.keyword[n - 1])) e.keyword = mm_trim(e.keyword.substr(0, n - 2));
            e.title = s.first < s.card1 ? mm_trim(lines[s.first]) : std::string();
            if (e.title.empty()) e.title = out[s.mid].title;
            for (size_t i = s.card1; i <= s.last; ++i)
                if (lines[i].empty() || lines[i][0] != '$') e.cards.push_back(mm_cardValues(lines[i], b.width, i == s.card1));
            while (e.cards.size() > 1 && e.cards.back().empty()) e.cards.pop_back();
            out[s.mid] = e;
        }
    }
    return out;
}

struct MmMatDb {
    bool found = false;
    std::string basis;     // "name" | "mid"
    int dbMid = 0;
    std::string name, tag, category, matType;
    double E_GPa = 0, rho_g_cm3 = 0, PR = 0;
};

// material_db.json에서 "N": { ... } 블록 텍스트 스캔 (matdb list 전례 재사용 패턴)
struct MmDbEntry {
    int mid = 0;
    std::string name, tag, category, matType;
    double E_GPa = 0, rho_g_cm3 = 0, PR = 0;
};

std::vector<MmDbEntry> mm_loadDb(const std::string& path) {
    std::vector<MmDbEntry> out;
    std::ifstream f(path);
    if (!f.is_open()) return out;
    std::stringstream ss;
    ss << f.rdbuf();
    std::string content = ss.str();
    size_t pos = content.find("\"materials\"");
    if (pos == std::string::npos) return out;

    auto findStr = [&](size_t from, size_t limit, const std::string& key) -> std::string {
        std::string pat = "\"" + key + "\"";
        size_t p = content.find(pat, from);
        if (p == std::string::npos || p > limit) return "";
        p = content.find(':', p);
        if (p == std::string::npos) return "";
        p = content.find('"', p + 1);
        if (p == std::string::npos || p > limit) return "";
        size_t e = content.find('"', p + 1);
        if (e == std::string::npos) return "";
        return content.substr(p + 1, e - p - 1);
    };
    auto findNum = [&](size_t from, size_t limit, const std::string& key) -> double {
        std::string pat = "\"" + key + "\"";
        size_t p = content.find(pat, from);
        if (p == std::string::npos || p > limit) return 0;
        p = content.find(':', p);
        if (p == std::string::npos) return 0;
        return std::atof(content.c_str() + p + 1);
    };

    size_t search = pos;
    while (true) {
        size_t q1 = content.find('"', search);
        if (q1 == std::string::npos) break;
        size_t q2 = content.find('"', q1 + 1);
        if (q2 == std::string::npos) break;
        std::string midStr = content.substr(q1 + 1, q2 - q1 - 1);
        search = q2 + 1;
        bool isNum = !midStr.empty();
        for (char c : midStr) if (!std::isdigit(static_cast<unsigned char>(c))) { isNum = false; break; }
        if (!isNum) continue;
        size_t col = content.find_first_not_of(" \t\n\r", search);
        if (col == std::string::npos || content[col] != ':') continue;
        size_t brace = content.find('{', col);
        if (brace == std::string::npos) continue;
        size_t limit = brace + 6000;   // 엔트리 스캔 범위 (matdb 전례 5000 유사)

        MmDbEntry e;
        e.mid = std::atoi(midStr.c_str());
        e.name = findStr(brace, limit, "name");
        e.tag = findStr(brace, limit, "tag");
        e.category = findStr(brace, limit, "category");
        e.matType = findStr(brace, limit, "mat_type");
        e.E_GPa = findNum(brace, limit, "E_GPa");
        e.rho_g_cm3 = findNum(brace, limit, "rho_g_cm3");
        e.PR = findNum(brace, limit, "PR");
        if (e.mid > 0 && (!e.name.empty() || !e.tag.empty())) out.push_back(e);
    }
    return out;
}

// 엄격 부분일치 — 짧은 이름("PL")의 우연 매칭 방지: 완전일치는 무제한,
// 부분일치는 포함되는 쪽 길이 ≥ 4 요구.
bool mm_nameHit(const std::string& title, const std::string& dbKey) {
    if (title.empty() || dbKey.empty()) return false;
    if (title == dbKey) return true;
    if (dbKey.size() >= 4 && title.find(dbKey) != std::string::npos) return true;
    if (title.size() >= 4 && dbKey.find(title) != std::string::npos) return true;
    return false;
}

// 매칭 우선순위: 재료 카드 제목(name-mat) > 파트 제목(name-part) > MID 일치(mid).
// basis 를 함께 보고해 신뢰도를 소비측에서 판단할 수 있게 한다.
MmMatDb mm_matchDb(const std::vector<MmDbEntry>& db, int mid,
                   const std::string& matTitle, const std::string& partTitle,
                   bool midFallback) {
    MmMatDb r;
    auto fill = [&](const MmDbEntry& e, const std::string& basis) {
        r.found = true; r.basis = basis;
        r.dbMid = e.mid; r.name = e.name; r.tag = e.tag;
        r.category = e.category; r.matType = e.matType;
        r.E_GPa = e.E_GPa; r.rho_g_cm3 = e.rho_g_cm3; r.PR = e.PR;
    };
    const std::string tm = mm_lower(mm_trim(matTitle));
    const std::string tp = mm_lower(mm_trim(partTitle));
    for (const auto& e : db) {
        if (mm_nameHit(tm, mm_lower(e.name)) || mm_nameHit(tm, mm_lower(e.tag))) {
            fill(e, "name-mat");
            return r;
        }
    }
    for (const auto& e : db) {
        if (mm_nameHit(tp, mm_lower(e.name)) || mm_nameHit(tp, mm_lower(e.tag))) {
            fill(e, "name-part");
            return r;
        }
    }
    if (midFallback) {
        for (const auto& e : db) {
            if (e.mid == mid) { fill(e, "mid"); return r; }
        }
    }
    return r;
}

std::string mm_defaultDbPath() {
#ifdef __linux__
    char buf[PATH_MAX];
    ssize_t n = readlink("/proc/self/exe", buf, sizeof(buf) - 1);
    if (n > 0) {
        buf[n] = '\0';
        std::string exeDir = mm_dirOf(buf);
        std::string cand = exeDir + "/materials/material_db.json";
        if (std::ifstream(cand).good()) return cand;
        cand = exeDir + "/../materials/material_db.json";
        if (std::ifstream(cand).good()) return cand;
    }
#endif
    if (std::ifstream("materials/material_db.json").good())
        return "materials/material_db.json";
    return "";
}

// ── connectivity ─────────────────────────────────────────────────────────────

// cid — `*CONTACT_…_ID` 카드의 접촉 ID(없으면 0 → JSON null). 결과 쪽(rcforc·contact_profile)의 접촉 id 와
// 잇는 열쇠다. ID 를 안 준 접촉의 번호는 LS-DYNA 가 매기므로 짐작해 채우지 않는다.
struct MmEdge {
    int a = 0, b = 0;
    int contactIndex = 0;
    int cid = 0;
    std::string type, title;
    double fs = 0, shloff = 0;
};

struct MmSingleSurface {
    int contactIndex = 0;
    int cid = 0;
    std::string type, title;
    double fs = 0, shloff = 0;
    std::vector<int> pids;   // 적용 범위 (빈 목록 = 전 파트)
};

// 보고용 접촉 제목 — `_ID` 카드는 CID 와 제목을 칸대로 가른 것(예전엔 `1ADD_to_3` 처럼 붙어 나왔다).
const std::string& mm_contactTitle(const ContactDef& c) {
    return c.hasId ? c.idTitle : c.title;
}

// SSID/MSID(+STYP)를 PID 목록으로 해석. SET_NODE/SET_SEGMENT는 노드→소유 파트로 환원.
// 세트는 정본 해석기(`set_members.h`)로 푼다 — `_ADD`·`_INTERSECT`·`_COLLECT` 를 따라가고, 못 풀면
// `resolved=false` 와 까닭(`why`)을 돌려준다. ⚠ 예전엔 `SetDef::ids` 를 직접 읽어 `*SET_PART_ADD` 를
// 가리키는 접촉이 **0쌍 · 미해석 0** 으로 사라졌다(파서가 세트 ID 멤버를 일부러 비워 두기 때문이다).
std::vector<int> mm_resolveSide(int sid, int styp,
                                const std::vector<SetDef>& sets,
                                const std::map<int, std::set<int>>& nodeOwners,
                                const std::vector<int>& allPids,
                                bool& resolved, std::string& why) {
    resolved = true;
    why.clear();
    std::vector<int> pids;
    auto addNodePids = [&](const std::vector<int>& nids) {
        std::set<int> acc;
        for (int nid : nids) {
            auto it = nodeOwners.find(nid);
            if (it != nodeOwners.end()) acc.insert(it->second.begin(), it->second.end());
        }
        pids.assign(acc.begin(), acc.end());
    };
    if (styp == 3) { pids.push_back(sid); return pids; }
    if (styp == 5) return allPids;
    const char* type = (styp == 2) ? "PART" : (styp == 4) ? "NODE" : (styp == 0) ? "SEGMENT" : nullptr;
    if (!type) {
        resolved = false;
        why = "STYP=" + std::to_string(styp) + " 는 파트로 풀지 않는다";
        return pids;
    }
    const SetMembers m = ct_setMembers(sets, sid, type);
    if (!m.resolved) {
        resolved = false;
        why = m.why;
        return pids;
    }
    if (styp == 2) {
        pids = m.ids;
    } else if (styp == 4) {
        addNodePids(m.ids);
    } else {   // SET_SEGMENT
        std::vector<int> nids;
        for (const auto& seg : m.segments)
            for (int nid : seg) if (nid > 0) nids.push_back(nid);
        addNodePids(nids);
    }
    return pids;
}

}  // namespace

// ── 메인 ─────────────────────────────────────────────────────────────────────

int runModelmeta(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("modelmeta", tabLine));
            return 1;
        }
    }
    MmConfig cfg;
    if (!mm_parseConfig(yamlFile, cfg, console)) return 1;
    // ★쓰기 관문(2026-11-07 · output_guard) — 메타 JSON 이 설정 · 모델 · 그 인클루드 · 재질 DB 와 같은 파일이면 읽기 · 쓰기 전에 거절한다
    {
        auto reads = KooRemapper::output_guard::configAndModel(yamlFile, cfg.model);
        reads.push_back({cfg.materialDb.empty() ? mm_defaultDbPath() : cfg.materialDb, "재질 DB"});
        if (KooRemapper::output_guard::refuse("modelmeta", {cfg.output + "_modelmeta.json"}, reads, console)) return 1;
    }

    console.info("[modelmeta] Model: " + cfg.model);

    KooRemapper::KFileReader reader;
    KooRemapper::Mesh mesh;
    // 메시도 인클루드 닫힘까지 읽는다(2026-10-16) — 재질·접촉 원문(mm_collectLines)은 이미 닫힘까지 모았는데 메시만
    // 주 덱이라 마스터 덱의 파트가 비었다. 인클루드가 없으면 예전과 같다.
    std::string closureNote;
    try { mesh = reader.readFileWithIncludes(cfg.model, &closureNote); }
    catch (const std::exception& e) {
        console.error("[modelmeta] read failed: " + std::string(e.what()));
        return 1;
    }
    if (!closureNote.empty()) console.info("[modelmeta] " + closureNote);

    auto collected = mm_collectLines(cfg.model);
    for (const auto& b : collected.blind)
        console.warning("[modelmeta] 못 본 인클루드 — 그 안의 파트·재질·접촉은 이 보고에 없다: " + b);
    auto rawLines = std::move(collected.lines);
    collected.lines.clear();
    // 덱 닫힘 지문(레시피 deck_sha256) — 닫힘을 다 읽었고 파일을 다 열었을 때만
    std::string recipeFingerprint;
    if (collected.complete && !collected.depthCut && !collected.mainSha.empty()) {
        const size_t cut = cfg.model.find_last_of("/\\");
        recipeFingerprint = KooRemapper::recipe::closureFingerprint(cut == std::string::npos ? cfg.model : cfg.model.substr(cut + 1),
                                                                    collected.mainSha, collected.closureFiles);
    }

    // 파트별 요소 분류
    std::map<int, std::vector<const KooRemapper::Element*>> byPart;
    std::map<int, std::set<int>> nodeOwners;   // nid → {pid}
    for (const auto& [eid, elem] : mesh.getElements()) {
        byPart[elem.partId].push_back(&elem);
        mesh.forEachElementNode(elem, [&](int nid) { nodeOwners[nid].insert(elem.partId); });   // 2차는 중간절점까지
    }
    std::vector<int> allPids;
    for (const auto& [pid, _] : byPart) allPids.push_back(pid);

    // 재료 메타 준비
    auto matCards = mm_scanMatCards(rawLines);
    std::string dbPath = cfg.materialDb.empty() ? mm_defaultDbPath() : cfg.materialDb;
    std::vector<MmDbEntry> db;
    if (!dbPath.empty()) {
        db = mm_loadDb(dbPath);
        console.info("[modelmeta] Material DB: " + dbPath + " (" +
                     std::to_string(db.size()) + " entries)");
    } else {
        console.warning("[modelmeta] material_db.json not found — db lookup skipped");
    }

    const auto densities = KooRemapper::part_cards::densities(rawLines);
    // MID 의 밀도 — 리더가 읽은 것, 없으면 재질 카드의 RO 칸. 모르면 0 이고 까닭을 적는다
    auto rhoOf = [&](int mid, std::string& why) {
        const auto d = densities.find(mid);
        const auto m = mesh.getMaterials().find(mid);
        if (mid <= 0) { why = " 번호를 읽지 못했다"; return 0.0; }
        if (m != mesh.getMaterials().end() && m->second.density > 0) return m->second.density;
        if (d != densities.end() && d->second.rho > 0) return d->second.rho;
        why = "(MID " + std::to_string(mid) + ")" + (d != densities.end() && !d->second.why.empty() ? " — " + d->second.why : std::string());
        return 0.0;
    };
    // 층 파트 — 제목과 두께(층의 합)를 이 op 의 메시에 얹어 아래의 셈(요소 두께 · 제목)이 같은 길로 읽게 한다. 섹션 번호는 덱에 없는 음수다
    const auto layered = KooRemapper::part_cards::layeredParts(rawLines);
    for (const auto& [pid, lp] : layered) {
        if (mesh.getParts().count(pid)) continue;
        double t = 0;
        for (const auto& ply : lp.plies) t += ply.thick;
        KooRemapper::Part part;
        part.id = pid;
        part.name = lp.title;
        part.sectionId = -pid;
        mesh.parts[pid] = part;
        if (t > 0) mesh.shellSections[-pid] = KooRemapper::SectionShellData(-pid, t);
    }

    // 요소가 제 두께를 가진 셸(섹션 T1 보다 앞선다) — EID → 두께(NaN = 못 읽음 · 0 = 섹션 T1 이 필요한데 없다 · COMPOSITE 는 아래 층마다). 예전엔
    // 보지 않아 셸 질량을 섹션 T1 하나로 셌다(말뭉치 덱에서 2.5 배까지 틀림 — 2026-12-22)
    const auto shellSecs = KooRemapper::part_cards::shellSections(rawLines);
    auto sectionT = [&](int pid) {   // 질량에 쓰는 섹션 두께 — 네 모서리(T1 ~ T4)의 평균. 모서리가 다 같으면 T1 그 값이다
        auto p = mesh.getParts().find(pid);
        if (p == mesh.getParts().end()) return 0.0;
        auto s = mesh.shellSections.find(p->second.sectionId);
        if (s == mesh.shellSections.end()) return 0.0;
        const auto c = shellSecs.find(p->second.sectionId);
        return c != shellSecs.end() && c->second.tapered ? c->second.t : s->second.thickness;
    };
    const std::map<int, double> elemT = KooRemapper::shellElementThickness(rawLines, mesh);
    const auto areaRho = KooRemapper::part_cards::areaDensityParts(rawLines);   // 밀도가 넓이당인 파트(*MAT_ADD_COHESIVE 의 ROFLG 1)
    // COMPOSITE 셸(*ELEMENT_SHELL_COMPOSITE · _LONG)의 층 카드 — 층 두께 · 층 MID 가 섹션 두께 · 파트 MID 를 덮는다(Vol_I)
    auto shellPlies = [&](const KooRemapper::Element& e) { return KooRemapper::shellElementPlies(mesh, e.id); };

    std::map<int, MmMatKfile> used;   // 파트와 층이 쓰는 재질
    auto kfileOf = [&](int mid) {
        MmMatKfile kf;
        auto mc = matCards.find(mid);
        if (mc != matCards.end()) kf = mc->second;
        auto pm = mesh.getMaterials().find(mid);
        if (pm != mesh.getMaterials().end()) {
            kf.parsed = true;
            kf.E = pm->second.E;
            kf.nu = pm->second.nu;
            kf.rho = pm->second.density;
            kf.sigy = pm->second.sigy;
        }
        return kf;
    };

    // ── 파트별 메트릭 ──
    struct PartOut {
        int pid = 0;
        std::string title;
        std::string elemClass;   // solid | shell | mixed
        int nElems = 0;
        double bbox[6] = {0, 0, 0, 0, 0, 0};
        double areaExt = 0, volume = 0;
        double massArea = 0;                // 셸 — LS-DYNA 가 질량에 쓰는 넓이(mm_shellMassArea)
        double proj[3] = {0, 0, 0};
        int mid = 0;
        MmMatKfile kf;
        std::vector<KooRemapper::CompositePly> layers;   // 층 파트의 층
        MmMatDb dbm;
        // P1-7 에서 더한 것들. **전부 새 키다** — 기존 10키 값은 한 줄도 건드리지 않았다
        // (plan2 조건: "기존 키 값 불변(하류 파서 보호)").
        int nNode = 0;                      // 이 파트 요소가 참조하는 **고유** 절점 수
        bool hasThickness = false;          // `*SECTION_SHELL` 의 T1 을 찾았나
        double thickness = 0;
        std::string thicknessWhy;           // 못 찾은 이유(찾았으면 빈 문자열)
        bool hasMass = false;
        double mass = 0;
        std::string massBasis;              // "volume*rho" | "area*t*rho" | "area*t_elem*rho"(요소가 제 두께를 가진 셸)
        std::string massWhy;                // 유도 못 한 이유
        bool hasEdge = false;
        double edgeMin = 0, edgeP50 = 0, edgeMax = 0;
        double dtLen = 0;                   // 시간 간격에 쓰는 요소 길이의 가장 작은 값(0 = 못 쟀다)
        int dtEid = 0;
        std::string dtWhy;
        std::string geomWhy;                // 기하 값을 낼 수 없는 이유(2차 솔리드) — 비었으면 냈다
    };
    std::vector<PartOut> parts;

    // 절점을 함께 쓰는 파트들(2026-12-26) — 접촉이나 구속이 없어도 이어진 파트를 덱 요지가 「떨어져 있다」 고 말하지 않게. 절점 하나를 셋이 쓰면
    // 가장 작은 PID 와의 짝만 적는다(이어졌는지는 그것으로 안다)
    std::unordered_map<int, int> nodeOwner;
    std::map<int, std::set<int>> sharesNodes;
    for (int pid : allPids) {
        PartOut po;
        po.pid = pid;
        po.nElems = static_cast<int>(byPart[pid].size());
        auto pit = mesh.getParts().find(pid);
        if (pit != mesh.getParts().end()) {
            po.title = pit->second.name;
            po.mid = pit->second.materialId;
        }

        int nSolid = 0, nShell = 0;
        bool first = true;
        for (const auto* e : byPart[pid]) {
            bool shell = (e->type == KooRemapper::ElementType::QUAD4);
            (shell ? nShell : nSolid)++;
            // 요소가 **참조하는** 절점 — 2차 솔리드는 중간절점까지(휜 모서리가 bbox 를 넓힐 수 있다)
            mesh.forEachElementNode(*e, [&](int nid) {
                V3 p;
                if (!mm_nodePos(mesh, nid, p)) return;
                if (first) {
                    po.bbox[0] = po.bbox[3] = p.x;
                    po.bbox[1] = po.bbox[4] = p.y;
                    po.bbox[2] = po.bbox[5] = p.z;
                    first = false;
                } else {
                    po.bbox[0] = std::min(po.bbox[0], p.x); po.bbox[3] = std::max(po.bbox[3], p.x);
                    po.bbox[1] = std::min(po.bbox[1], p.y); po.bbox[4] = std::max(po.bbox[4], p.y);
                    po.bbox[2] = std::min(po.bbox[2], p.z); po.bbox[5] = std::max(po.bbox[5], p.z);
                }
            });
        }
        po.elemClass = (nSolid && nShell) ? "mixed" : (nShell ? "shell" : "solid");

        // 고유 절점 수. `n_elems * 8` 이 아니다 — 요소가 절점을 공유하고 축퇴 요소는 같은 절점을
        // 두 번 쓴다(TET4 를 HEX8 로 적을 때 n4 가 네 번 반복된다). 2차 솔리드는 중간절점까지 센다.
        {
            std::set<int> uniq;
            for (const auto* e : byPart[pid])
                mesh.forEachElementNode(*e, [&](int nid) { uniq.insert(nid); });
            po.nNode = static_cast<int>(uniq.size());
            for (int nid : uniq)
                if (const auto [own, fresh] = nodeOwner.emplace(nid, pid); !fresh) {
                    sharesNodes[pid].insert(own->second);
                    sharesNodes[own->second].insert(pid);
                }
        }

        // 에지 길이 — min·max 는 정확히, p50 은 **고정 버킷 히스토그램**으로.
        // ⚠ 정렬하면 요소가 많은 덱에서 메모리가 터진다. 실측: 가장 큰 실덱이 요소 3,499,605개 ·
        // modelmeta 가 36.5초 / 2.13GB 인데 업로드 timeout 이 120초다(여유 3.3배). 요소당
        // `set<pair>` 를 쓰면 그 여유를 넘긴다. 그래서 두 번 훑고 상수 메모리로 낸다.
        //
        // ★모서리 표는 위상 정본(`topo::edgesOf`)이다(2026-10-17). 예전에는 여기 육면체 12모서리 사본을 모든 솔리드에 썼다 —
        //   사면체(TET4 꼴 `[n1,n2,n3,n4,n4,n4,n4,n4]`)에서 n1–n3 모서리가 **빠지고** 둘이 겹쳤다(실측: 가장 긴 모서리가
        //   n1–n3 = 10.0 인 사면체의 max 가 9.055). 2차 사면체를 코너로 재게 되면서 그대로 둘 수 없었다.
        {
            auto forEachEdge = [&](const auto& fn) {
                for (const auto* e : byPart[pid]) {
                    for (const auto& ed : KooRemapper::topo::edgesOf(e->topoType())) {
                        const int na = e->nodeIds[ed.first], nb = e->nodeIds[ed.second];
                        // 축퇴 에지 이른 탈출. ⚠ 아래 `L > 0` 필터와 **중복**이다(같은 절점이면
                        // 길이가 0 이다) — 돌연변이로 확인했다. 값이 아니라 비용만 줄인다.
                        if (na <= 0 || nb <= 0 || na == nb) continue;
                        V3 pa, pb;
                        if (!mm_nodePos(mesh, na, pa) || !mm_nodePos(mesh, nb, pb)) continue;
                        const double dx = pa.x - pb.x, dy = pa.y - pb.y, dz = pa.z - pb.z;
                        const double L = std::sqrt(dx * dx + dy * dy + dz * dz);
                        if (L > 0) fn(L);
                    }
                }
            };
            double lo = 0, hi = 0; long long cnt = 0;
            forEachEdge([&](double L) {
                if (!cnt || L < lo) lo = L;
                if (!cnt || L > hi) hi = L;
                ++cnt;
            });
            if (cnt) {
                po.hasEdge = true;
                po.edgeMin = lo;
                po.edgeMax = hi;
                if (hi <= lo) {
                    po.edgeP50 = lo;
                } else {
                    // 버킷 2048개. 상수 메모리이고 폭이 (hi-lo)/2048 이라 p50 오차가 그 이하다.
                    const int kB = 2048;
                    std::vector<long long> h(kB, 0);
                    const double w = (hi - lo) / kB;
                    forEachEdge([&](double L) {
                        int b = static_cast<int>((L - lo) / w);
                        if (b < 0) b = 0;
                        if (b >= kB) b = kB - 1;
                        ++h[b];
                    });
                    long long acc = 0;
                    const long long half = (cnt + 1) / 2;
                    for (int b = 0; b < kB; ++b) {
                        acc += h[b];
                        if (acc >= half) { po.edgeP50 = lo + (b + 0.5) * w; break; }
                    }
                }
            }
        }

        // 시간 간격에 쓰는 요소 길이(2026-12-26) — 솔리드는 부피 ÷ 가장 넓은 면, 사면체는 가장 짧은 높이(10 절점이면 그 절반), 셸은 넓이 ÷ min(가장 긴 변, 가장 긴
        // 대각선), 삼각형 셸은 가장 짧은 높이(이론서 26.1 · 26.3 · Vol_I 12-579 ISDO 0). 응집 요소는 길이가 아니라 강성과 밀도로 세고(Vol_I 12-525),
        // 두께 셸은 매뉴얼에 식이 없어 재지 않는다.
        {
            const auto ef = mesh.getPartSolidElform().find(pid);
            const bool cohesive = ef != mesh.getPartSolidElform().end() && ef->second >= 19 && ef->second <= 22;
            // 10 절점 사면체(ELFORM 16 · 17)의 길이는 4 절점 사면체의 절반이다(Vol_I 41-101 Remark 11). 섹션을 모르면 카드가 말한다 — 10 절점 카드이거나
            // 풀 때 10 절점이 되는 `_TET4TOTET10`(섹션은 16 이나 17 이어야 한다 — Vol_I 19-122)
            const auto tetHeights = [&](const KooRemapper::Element& e) {
                const auto t = e.topoType();
                if (t != KooRemapper::ElementType::TET4 && t != KooRemapper::ElementType::TET10) return 1.0;
                const auto* v = mesh.variantOf(e.id);
                const bool ten = ef != mesh.getPartSolidElform().end() ? ef->second == 16 || ef->second == 17
                               : t == KooRemapper::ElementType::TET10 || (v && v->kw >= 0 && mesh.variantKeywords[static_cast<size_t>(v->kw)].find("_TET4TOTET10") != std::string::npos);
                return ten ? 1.5 : 3.0;
            };
            int tshell = 0;
            for (const auto* e : byPart[pid]) {
                MmFaceGeom fg;
                double L = 0;
                if (e->type == KooRemapper::ElementType::QUAD4) {
                    const std::array<int, 4> f = {e->nodeIds[0], e->nodeIds[1], e->nodeIds[2], e->nodeIds[3]};
                    V3 v[4];
                    if (!mm_faceGeom(mesh, f, fg)) continue;
                    for (int k = 0; k < fg.nVerts; ++k) mm_nodePos(mesh, f[k], v[k]);
                    auto dist = [&](int a, int b) { const V3 d = mm_sub(v[a], v[b]); return std::sqrt(mm_dot(d, d)); };
                    double side = 0;
                    for (int k = 0; k < fg.nVerts; ++k) side = std::max(side, dist(k, (k + 1) % fg.nVerts));
                    const double base = fg.nVerts == 4 ? std::min(side, std::max(dist(0, 2), dist(1, 3))) : 0.5 * side;
                    if (base > 0) L = fg.area / base;
                } else {
                    if (cohesive) continue;
                    if (mesh.thickShellIds.count(e->id)) { ++tshell; continue; }
                    double widest = 0;
                    for (int fi : e->getValidFaceIndices())
                        if (mm_faceGeom(mesh, e->getFaceNodeIds(fi), fg)) widest = std::max(widest, fg.area);
                    if (widest > 0) L = tetHeights(*e) * mm_elementVolume(mesh, *e) / widest;
                }
                if (L > 0 && (po.dtLen <= 0 || L < po.dtLen)) { po.dtLen = L; po.dtEid = e->id; }
            }
            if (cohesive) po.dtWhy = "응집 요소는 길이가 아니라 강성과 밀도로 시간 간격을 센다";
            else if (tshell && po.dtLen <= 0) po.dtWhy = "두께 셸은 매뉴얼에 식이 없어 재지 않았다";
            else if (po.dtLen <= 0) po.dtWhy = "부피나 넓이가 있는 요소가 없다";
        }

        // 솔리드: 자유면 기준 (닫힌 표면 → 정사영 /2)
        if (nSolid) {
            auto faces = ct_extractSurface(mesh, pid);
            double pj[3] = {0, 0, 0};
            for (const auto& f : faces) {
                MmFaceGeom fg;
                if (!mm_faceGeom(mesh, f, fg)) continue;
                po.areaExt += fg.area;
                pj[0] += std::fabs(fg.areaVec.x);
                pj[1] += std::fabs(fg.areaVec.y);
                pj[2] += std::fabs(fg.areaVec.z);
            }
            po.proj[0] += pj[0] * 0.5;
            po.proj[1] += pj[1] * 0.5;
            po.proj[2] += pj[2] * 0.5;
            for (const auto* e : byPart[pid])
                if (e->type != KooRemapper::ElementType::QUAD4)
                    po.volume += mm_elementVolume(mesh, *e);
        }
        // 쉘: 요소면 단측 기준 (정사영 /2 없음, 부피 0)
        if (nShell) {
            for (const auto* e : byPart[pid]) {
                if (e->type != KooRemapper::ElementType::QUAD4) continue;
                std::array<int, 4> f = {e->nodeIds[0], e->nodeIds[1], e->nodeIds[2], e->nodeIds[3]};
                MmFaceGeom fg;
                if (!mm_faceGeom(mesh, f, fg)) continue;
                po.areaExt += fg.area;
                po.massArea += mm_shellMassArea(mesh, f, fg);
                po.proj[0] += std::fabs(fg.areaVec.x);
                po.proj[1] += std::fabs(fg.areaVec.y);
                po.proj[2] += std::fabs(fg.areaVec.z);
            }
        }

        // 재료
        po.kf = kfileOf(po.mid);
        // 밀도 — 층 파트는 층 두께로 평균한 값(두께가 다른 요소 · 두께 셸은 층을 그 비로 늘인다 — Vol_I *PART_COMPOSITE)
        std::string rhoWhy;
        const auto lay = layered.find(pid);
        const bool isLayered = lay != layered.end() && po.mid == 0;
        double rho = 0;
        if (!isLayered) {
            rho = po.kf.rho = rhoOf(po.mid, rhoWhy);
            if (po.mid > 0) used[po.mid] = po.kf;
        } else {
            double t = 0, m = 0;
            for (const auto& ply : lay->second.plies) {
                std::string why;
                const double r = rhoOf(ply.mid, why);
                po.layers.push_back(ply);
                if (ply.mid > 0) (used[ply.mid] = kfileOf(ply.mid)).rho = r;
                if (ply.thick == 0.0) continue;   // 두께 0 인 층(빠진 층 — Vol_I 의 Zero Thickness)은 무게가 없다
                if (!(ply.thick >= 0.0)) rhoWhy = " — 층 두께를 읽지 못했다";
                else if (r <= 0) rhoWhy = " — 층 재질" + why;
                t += ply.thick;
                m += ply.thick * r;
            }
            if (rhoWhy.empty() && t > 0) rho = m / t;
            else if (rhoWhy.empty()) rhoWhy = " — *PART_COMPOSITE 에 층이 없다";
        }
        if (!db.empty())
            po.dbm = mm_matchDb(db, po.mid, po.kf.title, po.title, cfg.dbMidFallback);

        // 두께 — 셸 파트의 `*SECTION_SHELL` Card 2 T1.
        //
        // ⚠ **TSHELL 은 두께를 내지 않는다.** `*SECTION_TSHELL` 에는 두께 칸이 **없다**(Card 1 은
        // SECID ELFORM SHRF NIP PROPT QR/IRID ICOMP TSHEAR). 그 자리를 따라가면 이 리포가 만든
        // 골든 3장에서 다음 섹션 세트의 Card 1 을 두께로 읽는다. 그래서 `null` + 이유다.
        //
        // ⚠ 파트가 `solid` 로 분류돼도 TSHELL 일 수 있다 — `elem_class` 는 **기하 기준**이고
        // TSHELL 요소는 육면체다(`conventions.elem_class` 에 적었다).
        if (po.elemClass == "shell" || po.elemClass == "mixed") {
            if (pit != mesh.getParts().end()) {
                auto sit = mesh.shellSections.find(pit->second.sectionId);
                if (sit != mesh.shellSections.end() && sit->second.thickness > 0) {
                    po.hasThickness = true;
                    po.thickness = sit->second.thickness;
                } else if (isLayered) {
                    po.thicknessWhy = "*PART_COMPOSITE 의 층 두께를 읽지 못했다";
                } else {
                    po.thicknessWhy = "*SECTION_SHELL " + std::to_string(pit->second.sectionId) +
                                      " 의 T1 을 찾지 못했다";
                }
            } else {
                po.thicknessWhy = "이 PID 의 *PART 카드가 없어 SECID 를 모른다";
            }
        } else {
            po.thicknessWhy = "이 파트는 " + po.elemClass + " 다 — 두께 칸이 없다";
        }

        // 요소가 제 두께(· 층)를 가진 셸이 있는 파트 — Σ 넓이 × 요소 두께 × 밀도. 없으면 아래의 넓이 × 섹션 T1 × 밀도 그대로
        bool ownT = false;
        double ownMass = 0;
        std::string ownWhy;
        if (po.elemClass == "shell" && (!elemT.empty() || !mesh.variantKeywords.empty())) {
            for (const auto* e : byPart[pid]) {
                const std::string at = "셸 요소 " + std::to_string(e->id);
                const std::array<int, 4> f = {e->nodeIds[0], e->nodeIds[1], e->nodeIds[2], e->nodeIds[3]};
                MmFaceGeom fg;
                const double area = mm_faceGeom(mesh, f, fg) ? mm_shellMassArea(mesh, f, fg) : 0.0;
                const auto plies = shellPlies(*e);
                if (!plies.empty()) {
                    ownT = true;
                    for (const auto& ply : plies) {
                        std::string why;
                        const double plyRho = rhoOf(ply.mid, why);
                        if (ply.thick == 0.0) continue;
                        if (!(ply.thick >= 0.0)) ownWhy = at + " 의 층 두께를 읽지 못했다";
                        else if (plyRho <= 0) ownWhy = at + " 의 층 재질 밀도를 모른다" + why;
                        else ownMass += area * ply.thick * plyRho;
                    }
                } else {
                    const auto it = elemT.find(e->id);
                    const double t = it == elemT.end() ? sectionT(pid) : it->second;
                    ownT = ownT || it != elemT.end();
                    if (!(t >= 0.0)) ownWhy = at + " 의 두께 칸(THIC)을 읽지 못했다";
                    else if (t == 0.0) ownWhy = at + " 의 두께를 모른다(두께 칸이 없거나 0 인데 *SECTION_SHELL T1 이 없다)";
                    else if (rho <= 0) ownWhy = "재질 밀도를 모른다" + rhoWhy;
                    else ownMass += area * t * rho;
                }
                if (ownT && !ownWhy.empty()) break;
            }
        }

        // 넓이당 비구조 질량(MAREA) — 층 파트는 제 카드, 그 밖은 섹션의 칸(2026-12-26). 수로 읽지 못하면 NaN
        double marea = 0;
        if (po.elemClass == "shell") {
            const auto sec = pit == mesh.getParts().end() ? shellSecs.end() : shellSecs.find(pit->second.sectionId);
            marea = isLayered ? lay->second.marea : sec == shellSecs.end() ? 0.0 : sec->second.marea;
        }

        // 질량. **0 으로 채우지 않는다** — 유도할 수 없으면 `null` 과 **이유**를 낸다.
        // (plan2 가 그것을 명시로 금지했다. 지금 셸의 `volume: 0` 이 그 실수의 전례다.)
        if (areaRho.count(pid)) {
            po.massWhy = "*MAT_ADD_COHESIVE 의 ROFLG 가 1 이라 밀도가 넓이당이다 — 부피로 셀 수 없다";
        } else if (std::isnan(marea)) {
            po.massWhy = "넓이당 비구조 질량(MAREA) 칸을 수로 읽지 못했다";
        } else if (ownT) {
            if (ownWhy.empty() && ownMass > 0) {
                po.hasMass = true;
                po.mass = ownMass;
                po.massBasis = "area*t_elem*rho";
            } else {
                po.massWhy = ownWhy.empty() ? "셸의 넓이가 0 이다" : ownWhy;
            }
        } else if (rho <= 0) {
            po.massWhy = "재질 밀도를 모른다" + rhoWhy;
        } else if (po.elemClass == "solid" && po.volume > 0) {
            po.hasMass = true;
            po.mass = po.volume * rho;
            po.massBasis = isLayered ? "volume*mean(rho_ply)" : "volume*rho";
        } else if (po.elemClass == "shell" && po.hasThickness && po.massArea > 0) {
            po.hasMass = true;
            po.mass = po.massArea * sectionT(pid) * rho;
            po.massBasis = isLayered ? "area*sum(t_ply*rho_ply)" : "area*t*rho";
        } else if (po.elemClass == "mixed") {
            po.massWhy = "솔리드와 셸이 섞인 파트다 — 한 기준으로 낼 수 없다";
        } else if (po.elemClass == "shell") {
            po.massWhy = po.hasThickness ? "셸의 넓이가 0 이다" : "셸인데 두께를 모른다(" + po.thicknessWhy + ")";   // 0 — 절점 차례가 꼬인(나비꼴) 사각
        } else {
            po.massWhy = "부피가 0 이다(제로두께 코히시브 등)";
        }
        if (po.hasMass && marea != 0) {
            po.mass += po.massArea * marea;
            po.massBasis += "+area*marea";
        }

        parts.push_back(po);
    }

    // ── connectivity ──
    auto contacts = ct_parseContacts(rawLines);
    // 접촉 카드의 칸이 `&변수` 면 값을 모른다(NaN → null) — 정지 마찰(Card 2 의 FS)을 0 으로 적으면 「마찰 없음」 으로 읽힌다
    constexpr double kUnknown = std::numeric_limits<double>::quiet_NaN();
    auto cellOf = [&](const ContactDef& c, int li, size_t k, double value) {
        if (li < 0 || li >= static_cast<int>(rawLines.size())) return value;
        const auto f = KooRemapper::deckscan::cardFields(rawLines[static_cast<size_t>(li)], c.cw);
        return k < f.size() && f[k].find('&') != std::string::npos ? kUnknown : value;
    };
    auto fsOf = [&](const ContactDef& c) { return cellOf(c, c.cardLine[1], 0, c.fs); };
    // SHLOFF — 선택 카드 G(일곱째)의 둘째 칸. 선택 카드가 어디서 시작하는지 모르는 형이면 이 값도 모른다
    auto shloffOf = [&](const ContactDef& c) {
        if (!c.layoutKnown) return kUnknown;
        return c.optLines.size() > 6 ? cellOf(c, c.optLines[6], 1, c.shloff) : 0.0;
    };
    auto sets = ct_parseSets(rawLines);
    ct_resolveSetRanges(sets, mesh);   // `_GENERATE` 범위를 덱에 정의된 ID 로 좁힌다
    std::vector<MmEdge> edges;
    std::vector<MmSingleSurface> singles;
    int unresolvedSides = 0;
    // 못 푼 접촉 면 — 개수만 내면 화면이 「무엇이 왜」 를 말할 수 없다. 까닭을 같이 든다.
    struct MmUnresolved { int contact, cid; std::string type, title, side; int sid, styp; std::string why; };
    std::vector<MmUnresolved> unresolved;
    bool edgesTruncated = false;

    auto partTitle = [&](int pid) -> std::string {
        auto it = mesh.getParts().find(pid);
        return (it != mesh.getParts().end()) ? it->second.name : "";
    };

    for (const auto& c : contacts) {
        bool okS = true, okM = true;
        std::string whyS, whyM;
        auto sPids = mm_resolveSide(c.ssid, c.sstyp, sets, nodeOwners, allPids, okS, whyS);
        bool singleSurface = (c.msid == 0 && c.mstyp == 0) ||
                             c.type.find("SINGLE_SURFACE") != std::string::npos;
        if (!okS) {
            ++unresolvedSides;
            unresolved.push_back({c.index, c.idCid, c.type, mm_contactTitle(c), "slave", c.ssid, c.sstyp, whyS});
        }

        if (singleSurface) {
            MmSingleSurface ss;
            ss.contactIndex = c.index;
            ss.type = c.type;
            ss.title = mm_contactTitle(c);
            ss.cid = c.idCid;
            ss.fs = fsOf(c);
            ss.shloff = shloffOf(c);
            if (c.sstyp != 5) ss.pids = sPids;
            singles.push_back(ss);
            continue;
        }
        auto mPids = mm_resolveSide(c.msid, c.mstyp, sets, nodeOwners, allPids, okM, whyM);
        if (!okM) {
            ++unresolvedSides;
            unresolved.push_back({c.index, c.idCid, c.type, mm_contactTitle(c), "master", c.msid, c.mstyp, whyM});
        }

        std::set<std::pair<int, int>> seen;
        for (int a : sPids) {
            for (int b : mPids) {
                if (a == b) continue;
                auto key = std::minmax(a, b);
                if (!seen.insert(key).second) continue;
                if (static_cast<int>(edges.size()) >= cfg.maxEdges) { edgesTruncated = true; break; }
                MmEdge e;
                e.a = key.first; e.b = key.second;
                e.contactIndex = c.index;
                e.type = c.type; e.title = mm_contactTitle(c); e.fs = fsOf(c); e.shloff = shloffOf(c); e.cid = c.idCid;
                edges.push_back(e);
            }
            if (edgesTruncated) break;
        }
    }

    // 기하학적 접촉쌍 탐지 (옵션)
    std::vector<ct_PairResult> geoPairs;
    if (cfg.detect) {
        console.info("[modelmeta] Geometric contact detection (gap_tol=" +
                     std::to_string(cfg.gapTol) + ") ...");
        // 겉면을 세지 못하는 2차 솔리드(ELFORM 25 ~ 28)는 뺀다 — 앞 여덟 절점을 육면체로 본 없는 면으로 쌍을 냈다(contact detect 와 같다 · 2026-12-26)
        std::vector<int> known = allPids;
        const auto unknown = KooRemapper::figure::unknownFacePids(mesh, allPids);
        for (const auto& u : unknown) known.erase(std::remove(known.begin(), known.end(), u.first), known.end());
        if (!unknown.empty()) console.warning("[modelmeta] " + KooRemapper::figure::unknownFaceWhy(mesh, allPids) + " — geometric_edges 에서 그 파트를 뺐다");
        auto surfaces = ct_extractAllSurfaces(mesh, known);
        geoPairs = ct_detectAllPairs(surfaces, known, known, mesh,
                                     cfg.gapTol, cfg.normalAngleDeg);
    }

    // ── 모델 bbox ──
    //
    // ★기준을 **두 가지 다** 낸다. 한 JSON 안에서 `model.bbox_*`(전체 절점)과
    //   `parts[].bbox_*`(요소 기준)이 **같은 이름으로 다른 기준**이었다 — 읽는 쪽이 구분할
    //   방법이 없었다. 현장에서 그 혼동이 낙하판을 기기 밖 53mm 에 놓았다(요소 기준 14.55mm
    //   vs 전체 절점 67.50mm). 그래서 `bbox_basis` 를 적고 요소 기준 값을 함께 싣는다.
    //
    // 전체-절점 루프를 여기 따로 두지 않는다 — `Mesh::bboxReport()` 가 정본이고
    // 한 번 순회로 둘 다 낸다(실사용 덱이 절점 13,366,933개다).
    // ★2차 솔리드(2026-10-17) — 리더가 절점 칸을 다 읽고 코너를 제자리에 놓는다. 그래서 값은 **코너로 잰 값**이다
    //   (`geometry_basis: corners` — 모서리가 곧으면 정확하고, 중간절점이 휜 모서리는 곧게 본다). n_node·bbox·고아는
    //   중간절점까지 세어 정확하다. 기하를 믿을 수 없는 파트(코너 차례를 모르는 ELFORM 25-28 · 칸이 모자란 카드)만
    //   null + 까닭이다 — 판정은 세 그림 op 과 **같은 함수**다(갈리면 못 믿는다).
    //   (2026-10-16 까지는 앞 8칸만 담아 TET10 이 육면체로 읽혔고 — 부피 -48.4% — 2차 파트 전부를 null 로 냈다.
    //    처음에는 값을 내고 `second_order` 만 표시했는데, 플래그를 **안 읽는** 소비자(`kr2datahub` · 리스크 앱 어댑터)가
    //    그 부피를 그대로 실었다. 그래서 틀린 줄 아는 값은 지금도 숫자로 내지 않는다.)
    const auto mmBox = mesh.bboxReport();
    const auto mmBad2nd = KooRemapper::figure::secondOrderSolidPids(mesh);
    std::set<int> mmBad2ndPids;
    for (const auto& pe : mmBad2nd) mmBad2ndPids.insert(pe.first);
    std::map<int, int> mm2ndElform;                     // 2차 파트 → ELFORM(요소가 있는 파트만)
    for (const auto& pe : mesh.getPartSolidElform())
        if (KooRemapper::figure::isSecondOrderElform(pe.second) && byPart.count(pe.first)) mm2ndElform[pe.first] = pe.second;
    for (const auto& pe : mmBad2nd) mm2ndElform.emplace(pe);   // 섹션이 덱에 없는 파트(ELFORM 0) — 값이 빈 까닭을 이 목록만 보는 화면도 말한다
    if (!mmBad2nd.empty()) {
        console.warning("[modelmeta] " + KooRemapper::figure::secondOrderSolidWhy(mmBad2nd, mesh));
        console.warning("[modelmeta] 그 파트의 volume·area_ext·proj·edge_len·mass 는 JSON 에 null 과 까닭(geometry_reason·"
                        "mass_reason)으로 낸다.");
    }
    {
        const auto mmCorner = KooRemapper::figure::secondOrderCornerPids(mesh);
        for (const auto& pe : mmCorner) mm2ndElform.emplace(pe);   // 섹션이 덱에 없어도 카드의 절점으로 2차인 줄 안다
        if (!mmCorner.empty())
            console.info("[modelmeta] " + KooRemapper::figure::secondOrderCornerNote(mmCorner) +
                         " — 기하 값은 코너로 잰다(part.geometry_basis = corners)");
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(mesh); !w.empty()) console.warning("[modelmeta] " + w);
    std::string noValue;   // E 나 nu 를 내지 않은 재질(2026-12-26 — 예전엔 못 푼 PR 을 0 으로, 곡선으로 준 고무의 E 를 쓰이지 않는 A · B 로 냈다)
    for (const auto& [mid, kf] : used)
        if (kf.parsed ? kf.E == 0 || std::isnan(kf.nu)
                      : !kf.cards.empty() && kf.cards[0].find_first_of("&<") != std::string::npos && KooRemapper::mergemat::elasticCard(kf.keyword, "", 10).known &&
                            KooRemapper::KFileReader::isSupportedMaterial(KooRemapper::deckscan::kwBare(KooRemapper::deckscan::keywordToken(kf.keyword)).substr(1)))   // 싣지 않는 재질(003 …)은 본디 E · nu 를 내지 않는다
            noValue += (noValue.empty() ? "MID " : ", ") + std::to_string(mid) + "(" + kf.keyword + ")";
    if (!noValue.empty())
        console.warning("[modelmeta] " + noValue + " 의 E · nu 가운데 모르는 것은 내지 않는다 — 칸을 수로 읽지 못했거나(`&변수` 의 값이 *PARAMETER 에서 하나로 정해지지 "
                        "않는다), *MAT_027 의 Card 2 에 곡선(LCID)이 있어 A · B 가 쓰이지 않거나(Vol_II 2-279), E 나 A + B 가 0 이다");
    for (auto& p : parts) {
        for (const auto& pe : mmBad2nd) {
            if (pe.first != p.pid) continue;
            p.geomWhy = "2차 솔리드(" + KooRemapper::figure::solidElformText(pe.second) + ") — " +
                        KooRemapper::figure::secondOrderSolidReason(mesh, pe.first, pe.second) +
                        "(그 기하로 잰 값은 믿을 수 없다)";
            p.hasMass = false;
            p.massBasis.clear();
            p.massWhy = "부피를 믿을 수 없어 질량도 낼 수 없다. " + p.geomWhy;
        }
    }
    // 고아 수는 칸이 모자란 2차 카드가 있을 때만 **상한**이다 — 못 읽은 칸의 절점이 고아로 잡힌다.
    // 센 값이 0 이면 그것은 참이다(참조가 줄어도 참 고아가 사라지지는 않는다).
    const bool mmOrphanUnsure = !mesh.getPartIncompleteSolids().empty() && mmBox.orphanNodes > 0;
    // ★리더가 같은 번호의 뒤 카드에 덮여 잃은 요소(2026-11-17 · DF-14) — 솔리드 · 셸처럼 족을 건넌 번호도 요소 표가 하나라 앞 정의를
    //   잃는다. 위 파트 목록은 남은 요소로 만드니 요소를 다 잃은 파트는 목록에 없다 — 그 수를 `parts_missing` 으로 싣는다.
    //   고아 절점(`orphan_nodes`)은 잃은 요소만 쓰던 절점을 이미 센다
    //   절점 칸이 모자라 담지 못한 카드(2026-12-23)도 그 표에 든다 — 겹침 수(`element_id_collisions`)에서는 뺀다
    size_t mmLostElements = 0, mmPartsMissing = 0;
    for (const auto& [pid, n] : mesh.readerLostElements) {
        mmLostElements += n;
        if (!byPart.count(pid)) ++mmPartsMissing;
    }
    mmLostElements -= mesh.readerShortElements;
    // 파트 카드 둘 이상이 정의한 PID(2026-12-25) — 앱이 새 부품에 이미 쓰인 번호를 다시 주면 그 덱에 같은 번호의 파트가 둘이다
    // 서로 다른 케이스(*CASE)에서만 읽히는 두 정의는 겹침이 아니다(2026-12-26) — 다만 이 보고의 그 파트는 뒤에 적힌 정의라 말해 둔다
    std::string mmDuplicateParts, mmCaseParts;
    {
        std::map<int, std::vector<size_t>> cards;
        const size_t end = KooRemapper::deckscan::firstEndLine(rawLines);   // 그 뒤는 LS-DYNA 가 읽지 않는다(인클루드는 제 *END 에서 이미 잘렸다)
        for (const auto& p : KooRemapper::part_cards::parts(rawLines)) if (p.card < end) cards[p.pid].push_back(p.card);
        const KooRemapper::CaseScope scope(rawLines, collected.included);
        for (const auto& [pid, at] : cards) {
            if (at.size() < 2) continue;
            bool twice = false;
            for (size_t k = 1; k < at.size() && !twice; ++k) twice = scope.firstTogether(at, k) < k;
            std::string& to = twice ? mmDuplicateParts : mmCaseParts;
            to += (to.empty() ? "" : ", ") + std::to_string(pid);
        }
    }
    if (!mmCaseParts.empty())
        console.info("[modelmeta] 케이스(*CASE)마다 따로 정의한 파트가 있다(PID " + mmCaseParts + ") — 이 보고의 제목 · 재질 · 섹션은 덱에 뒤에 적힌 정의의 것이다");
    if (mesh.readerShortElements > 0)
        console.warning("[modelmeta] 절점 칸이 모자란 요소 카드 " + std::to_string(mesh.readerShortElements) + "개를 리더가 담지 못했다(첫 요소 " +
                        std::to_string(mesh.readerShortFirstEid) + ")" + mesh.twoLineTshellText() + " — 요소 수와 파트 값에서 그 요소가 빠진다");
    if (mmLostElements > 0)
        console.warning("[modelmeta] 요소 번호가 겹쳐 리더가 앞 정의 " + std::to_string(mmLostElements) + "개를 잃었다 — 요소가 하나도 남지 "
                        "않은 파트 " + std::to_string(mmPartsMissing) + "개는 parts 목록에 없다. 솔리드 · 셸처럼 족을 건넌 겹침은 LS-DYNA 는 "
                        "받지만 이 도구는 한 표로 읽는다 — 덱을 쓰는 op 은 이 덱을 거절한다(info 가 겹친 블록을 짚는다)");

    const double mb[6] = {mmBox.allMin.x, mmBox.allMin.y, mmBox.allMin.z,
                          mmBox.allMax.x, mmBox.allMax.y, mmBox.allMax.z};

    // ── JSON 출력 ──
    std::string outPath = cfg.output + "_modelmeta.json";
    std::ofstream rf(outPath);
    if (!rf.is_open()) {
        console.error("[modelmeta] Cannot write: " + outPath);
        return 1;
    }
    char nb[64];
    auto num = [&](double v) -> std::string {
        snprintf(nb, sizeof(nb), "%.6g", v);
        return std::string(nb);
    };
    auto fsText = [&](double v) { return std::isnan(v) ? std::string("null") : num(v); };
    auto shloffText = [&](double v) { return v == 0 ? std::string() : ", \"shloff\": " + fsText(v); };

    auto kfile = [&](const MmMatKfile& kf) {
        bool firstKv = true;
        auto kv = [&](const std::string& k, const std::string& v, bool quote) {
            if (!firstKv) rf << ", ";
            firstKv = false;
            rf << "\"" << k << "\": " << (quote ? "\"" + mm_jsonEsc(v) + "\"" : v);
        };
        if (!kf.keyword.empty()) kv("keyword", kf.keyword, true);
        if (!kf.title.empty()) kv("name", kf.title, true);
        if (kf.parsed) {
            if (kf.E != 0) kv("E", num(kf.E), false);   // 0 · NaN 은 「모른다」 다(리더) — 아래 [WARN] 이 말한다
            if (!std::isnan(kf.nu)) kv("nu", num(kf.nu), false);
            kv("rho", num(kf.rho), false);
            if (kf.sigy > 0) kv("sigy", num(kf.sigy), false);
        } else if (kf.rho > 0) {
            kv("rho", num(kf.rho), false);
        }
    };
    rf << "{\n";
    rf << "  \"model\": {\n"
       << "    \"file\": \"" << mm_jsonEsc(cfg.model) << "\",\n"
       << "    \"nodes\": " << mesh.getNodes().size() << ",\n"
       << "    \"elements\": " << mesh.getElements().size() << ",\n"
       << "    \"parts\": " << parts.size() << ",\n"
       << "    \"bbox_min\": [" << num(mb[0]) << ", " << num(mb[1]) << ", " << num(mb[2]) << "],\n"
       << "    \"bbox_max\": [" << num(mb[3]) << ", " << num(mb[4]) << ", " << num(mb[5]) << "],\n"
       << "    \"bbox_basis\": \"all_nodes\",\n"
       << "    \"bbox_used_min\": [" << num(mmBox.usedMin.x) << ", " << num(mmBox.usedMin.y)
       << ", " << num(mmBox.usedMin.z) << "],\n"
       << "    \"bbox_used_max\": [" << num(mmBox.usedMax.x) << ", " << num(mmBox.usedMax.y)
       << ", " << num(mmBox.usedMax.z) << "],\n"
       << "    \"bbox_used_basis\": \"nodes_referenced_by_elements\",\n"
       << "    \"orphan_nodes\": "
       << (mmOrphanUnsure ? std::string("null") : std::to_string(mmBox.orphanNodes)) << ",\n"
       << "    \"orphan_nodes_reason\": "
       << (mmOrphanUnsure ? "\"절점 칸이 모자란 2차 카드가 있어 못 읽은 칸의 절점을 고아로 센다 — 센 값은 "
                            "상한일 뿐이다(" + std::to_string(mmBox.orphanNodes) + "개)\""
                          : std::string("null")) << ",\n"
       << "    \"element_id_collisions\": " << mmLostElements << ",\n"
       << "    \"duplicate_parts\": [" << mmDuplicateParts << "],\n"
       << "    \"parts_missing\": " << mmPartsMissing << ",\n"
       << "    \"second_order_solid_pids\": [";
    {
        size_t i = 0;
        for (const auto& [pid, ef] : mm2ndElform)
            rf << (i++ ? ", " : "") << "{\"pid\": " << pid << ", \"elform\": " << ef
               << ", \"geometry_basis\": " << (mmBad2ndPids.count(pid) ? "null" : "\"corners\"") << "}";
    }
    rf << "],\n";
    // 해석 설정(2026-12-26) — 덱에 적힌 값 그대로 · 카드가 없거나 수로 읽지 못하면 null. materials 와 같은 까닭으로 `model` 안에 둔다
    {
        const auto run = KooRemapper::deckrun::read(rawLines);
        auto cell = [&](bool has, double v) { return has ? num(v) : std::string("null"); };
        rf << "    \"run\": {\"endtim\": " << cell(run.hasEnd, run.end) << ", \"tssfac\": " << cell(run.hasStep, run.tssfac)
           << ", \"dt2ms\": " << cell(run.hasStep, run.dt2ms) << ", \"endcyc\": " << fsText(run.endcyc) << ", \"d3plot_dt\": " << cell(run.hasPlot, run.plot)
           << ", \"d3plot_lcdt\": " << fsText(run.lcdt) << ", \"d3plot_npltc\": " << fsText(run.npltc) << ", \"velocity\": ";
        if (run.velocityCards)
            rf << "{\"vector\": [" << num(run.v[0]) << ", " << num(run.v[1]) << ", " << num(run.v[2]) << "], \"keyword\": \"" << run.velocityKeyword
               << "\", \"rows\": " << run.velocityCards << ", \"local\": " << (run.local ? "true" : "false") << ", \"mixed\": " << (run.mixed ? "true" : "false") << "}";
        else rf << "null";
        rf << ", \"spin\": " << (run.spin ? "true" : "false") << ", \"imflag\": " << fsText(run.imflag) << ", \"unread\": [";
        for (size_t k = 0; k < run.unread.size(); ++k) rf << (k ? ", " : "") << "\"" << mm_jsonEsc(run.unread[k]) << "\"";
        rf << "]},\n";
    }
    // 파트와 층이 쓰는 재질 카드의 칸 — 플랫폼의 덱 비교가 견준다. 최상위 키를 늘리지 않으려 `model` 안에 둔다(재고 계약)
    rf << "    \"materials\": {";
    {
        size_t i = 0;
        for (const auto& [mid, kf] : used) {
            rf << (i++ ? ",\n" : "\n") << "      \"" << mid << "\": {";
            kfile(kf);
            rf << (kf.keyword.empty() && kf.title.empty() && !kf.parsed && kf.rho <= 0 ? "" : ", ") << "\"cards\": [";
            for (size_t k = 0; k < kf.cards.size(); ++k) rf << (k ? ", " : "") << "\"" << mm_jsonEsc(kf.cards[k]) << "\"";
            rf << "]}";
        }
        rf << (i ? "\n    " : "") << "},\n";
    }
    // ★인클루드 닫힘(사용자 결정 Q4 · 2026-12-12) — 정본 include_closure 가 따라간 맨 `*INCLUDE` 이름마다(읽은 차례 · 중첩 포함) 적힌 그대로의 이름
    //   (`␣+` 이음은 붙인 이름) · 적힌 파일(주 덱 폴더 기준 상대 · 주 덱은 "") · 줄 · 찾았나 · 까닭, 그리고 따라가지 않은 인클루드 카드
    //   (`*INCLUDE_TRANSFORM` …). 플랫폼 업로드 메타의 meta.includes 는 이 names[].name 이다(Python 훑기는 이 칸이 없는 옛 바이너리에서만).
    //   `model` 안의 칸이다 — 최상위 네 키(model · parts · connectivity · conventions)는 그대로 둔다(재고 계약 · test_modelmeta_inventory A-4)
    {
        // 적힌 파일은 주 덱 폴더 기준 — 셈은 공용 util::relpathOf 한 곳(이월 적용 · battery *INCLUDE 이름과 같은 규칙 · test_relpath_single)
        auto rel = [&](const std::string& p) -> std::string {
            if (p.empty() || p == cfg.model) return "";
            return KooRemapper::util::relpathOf(p, mm_dirOf(cfg.model));
        };
        auto whyOf = [&](const KooRemapper::include_closure::NameRef& r) -> std::string {
            for (const auto& u : collected.unresolved)
                if (u.file == r.file && u.line == r.firstLine && u.name == r.name) return u.why;
            return "";
        };
        rf << "    \"include_closure\": {\n"
           << "      \"complete\": " << (collected.complete ? "true" : "false") << ",\n"
           << "      \"depth_cut\": " << (collected.depthCut ? "true" : "false") << ",\n"
           << "      \"names\": [";
        for (size_t i = 0; i < collected.refs.size(); ++i) {
            const auto& r = collected.refs[i];
            using W = KooRemapper::include_closure::NameRef::What;
            const char* what = r.what == W::Followed ? "followed" : r.what == W::Unresolved ? "unresolved" : r.what == W::Cycle ? "cycle" : "depth_cut";
            const std::string why = r.what == W::Unresolved ? whyOf(r) : std::string();
            rf << (i ? ",\n        " : "\n        ") << "{\"name\": \"" << mm_jsonEsc(r.name) << "\", \"file\": \"" << mm_jsonEsc(rel(r.file))
               << "\", \"line\": " << r.firstLine << ", \"found\": " << (r.what == W::Unresolved ? "false" : "true")
               << ", \"what\": \"" << what << "\", \"why\": " << (why.empty() ? std::string("null") : "\"" + mm_jsonEsc(why) + "\"") << "}";
        }
        rf << (collected.refs.empty() ? "" : "\n      ") << "],\n"
           << "      \"not_followed\": [";
        for (size_t i = 0; i < collected.notFollowed.size(); ++i) {
            const auto& n = collected.notFollowed[i];
            rf << (i ? ",\n        " : "\n        ") << "{\"keyword\": \"" << mm_jsonEsc(n.keyword) << "\", \"name\": \"" << mm_jsonEsc(n.name)
               << "\", \"file\": \"" << mm_jsonEsc(rel(n.file)) << "\", \"line\": " << n.line << "}";
        }
        rf << (collected.notFollowed.empty() ? "" : "\n      ") << "]\n"
           << "    }\n";
    }
    rf << "  },\n";
    rf << "  \"conventions\": {\n"
       << "    \"area_ext\": \"solid: free-face sum; shell: one-sided element area. 굽은(네 절점이 한 평면에 없는) 사각은 면 중심 4 분할의 합이다 — "
          "어느 절점부터 적혔는지와 무관하다(2026-12-23 — 그 전엔 v0-v2 대각으로 나눴다)\",\n"
       << "    \"proj\": \"solid: sum(area*|n.axis|)/2 (closed); shell: no /2 (open)\",\n"
       << "    \"volume\": \"solid cell face-pyramid decomposition; shell: 0\",\n"
       // 아래는 P1-7 에서 더한 관례들. 값이 아니라 **무슨 기준으로 낸 값인가**를 적는다 —
       // 같은 파일을 두고 `info` 와 여기가 다른 숫자를 말하던 것이 그 기준 차이였다.
       << "    \"parts_basis\": \"요소가 참조한 PID 기준. *PART 카드만 있고 요소가 없는 PID 는 "
          "세지 않는다 — `info` 의 Parts 도 같은 기준이다(2026-12-26 — 그 전의 info 는 맨 *PART 카드를 세었다)\",\n"
       << "    \"bbox\": \"parts[].bbox_* 와 model.bbox_used_*: 요소가 참조한 절점만. "
          "⚠ model.bbox_* 는 **`*NODE` 전체**다(고아 포함) — 전에 여기 '고립 절점은 들어오지 "
          "않는다' 고 적혀 있었는데 **사실이 아니었다**(실측: 고아를 x=-40 에 둔 덱에서 "
          "model.bbox_min.x = -40, bbox_used_min.x = 0). 낙하판·접촉면은 **used 기준**으로 "
          "놓아라 — 현장 덱에서 두 기준이 14.55mm vs 67.50mm 로 갈려 낙하판이 기기 밖 53mm 에 "
          "생겼다. 기준은 bbox_basis/bbox_used_basis 가 말한다\",\n"
       << "    \"second_order\": \"part.second_order=true 면 2차(고차) 솔리드 파트다(ELFORM 16·17·23-29 — elform 0 은 섹션이 덱에 없어 카드의 절점으로 가린 것). "
          "리더가 절점 칸을 다 읽고 코너를 제자리에 놓으므로 volume·area_ext·proj·edge_len·mass 는 **코너로 잰 값**이다 — "
          "part.geometry_basis = corners. 모서리가 곧으면 정확하고, 중간절점이 휜 모서리는 곧게 본다. n_node·bbox·"
          "model.orphan_nodes 는 중간절점까지 세어 정확하다. 코너 차례를 매뉴얼 본문이 적지 않은 ELFORM(25·26·27·28)과 "
          "절점 칸이 모자란 카드(노드를 8+2 로 쪼갠 덱 등)가 든 파트만 기하가 null(geometry_basis = null)이고 까닭을 "
          "geometry_reason·mass_reason 에 적는다 — `section`·`surfview`·`stackdiagram` 은 같은 판정으로 그 파트를 "
          "**거절**한다. 칸이 모자란 카드가 있으면 model.orphan_nodes 는 상한이라 0 이 아닐 때 null + "
          "orphan_nodes_reason 이다. (2026-10-16 까지는 리더가 앞 8칸만 담아 2차 파트 전부가 null 이었다)\",\n"
       << "    \"geometry_basis\": \"그 파트의 기하 값을 무엇으로 쟀나 — nodes(1차 요소 · 절점 전부가 코너다) · "
          "corners(2차 솔리드 · 코너만 — 휜 모서리는 곧게 본다) · null(기하를 믿을 수 없어 내지 않았다)\",\n"
       << "    \"elem_class\": \"**기하 기준**이다. TSHELL 요소는 육면체라 solid 로 센다 — "
          "카드 키워드 기준이 아니다\",\n"
       << "    \"n_node\": \"그 파트 요소가 참조한 **고유** 절점 수. 축퇴 요소는 같은 절점을 "
          "여러 번 쓰므로 n_elems*8 이 아니다 2차 솔리드는 중간절점까지 센다(절점 칸이 모자란 카드가 든 파트는 null)\",\n"
       << "    \"thickness\": \"셸만. *SECTION_SHELL Card 2 의 T1(요소가 제 두께를 가진 셸도 — 그 두께는 mass 에만 든다). "
          "*SECTION_TSHELL 에는 두께 칸이 **없어** TSHELL 은 null 이다. *PART_COMPOSITE 셸은 층 두께의 합이다\",\n"
       << "    \"mass\": \"유도할 수 없으면 **0 이 아니라 null + reason** 이다. solid: volume*rho, shell: area*t*rho(섹션 T1 — T2 ~ T4 가 다르면 네 모서리의 평균), "
          "요소가 제 두께를 가진 셸 파트: area*t_elem*rho — 요소마다 *ELEMENT_SHELL_THICKNESS 의 코너 두께 평균(0 은 섹션 T1) · "
          "COMPOSITE 는 층마다 두께 × 그 층 MID 의 밀도(2026-12-22 — 그 전엔 섹션 T1 하나로 셌다). 셸의 넓이는 LS-DYNA 가 질량에 쓰는 "
          "값이다 — 굽은 사각은 면적벡터를 네 코너의 법선에 정사영한 값의 평균이라 area_ext 보다 작다(2026-12-23). *PART_COMPOSITE: 셸은 "
          "area*sum(t_ply*rho_ply), 두께 셸은 volume*mean(rho_ply)(층 두께로 평균). 밀도는 재질 카드의 RO 칸이다(어느 재질이든 — 2026-12-24). "
          "셸은 넓이당 비구조 질량(*SECTION_SHELL · *PART_COMPOSITE 의 MAREA)을 더한다 — 그때 mass_basis 뒤에 +area*marea 가 붙는다(2026-12-26 — 그 전엔 "
          "더하지 않았다). *MAT_ADD_COHESIVE 의 ROFLG 가 1 인 파트는 밀도가 넓이당이라 null 이다. *PART_INERTIA 의 질량은 들지 않는다\",\n"
       << "    \"layers\": \"층 파트(*PART_COMPOSITE)에만 있다. 카드에 적힌 차례로 층마다 [MID, 두께, 재질 각(도)]. 층 파트의 material.mid 는 0 이다\",\n"
       << "    \"materials\": \"model 안의 칸. 파트와 층이 쓰는 재질 — MID 마다 읽은 값과 cards(카드마다 칸의 값을 콤마로 이은 글. 첫 카드는 MID 를 뺀 RO 부터, 빈 칸은 0, "
          "뒤쪽의 0 은 뺐다). 곡선 칸에는 번호가 있고 곡선의 값은 없다\",\n"
       << "    \"edge_len\": \"min/max 는 정확값, p50 은 버킷 2048개 히스토그램(오차 (max-min)/2048 "
          "이하). 축퇴 에지는 빼고 센다\",\n"
       << "    \"dt_len\": \"LS-DYNA 가 시간 간격에 쓰는 요소 길이의 가장 작은 값과 그 요소 번호. 솔리드는 부피/가장 넓은 면, 사면체는 가장 짧은 높이, "
          "셸은 넓이/min(가장 긴 변, 가장 긴 대각선), 삼각형 셸은 가장 짧은 높이다. 이 값을 재질의 음속으로 나누고 0.9 를 곱하면 그 파트의 "
          "시간 간격 어림이다(강체 파트는 시간 간격을 정하지 않는다). 응집 요소와 두께 셸은 null 이고 까닭은 dt_len_reason 에 있다\",\n"
       << "    \"model.run\": \"덱에 적힌 해석 설정 — endtim · endcyc(*CONTROL_TERMINATION) · tssfac · dt2ms(*CONTROL_TIMESTEP) · d3plot_dt · d3plot_lcdt · d3plot_npltc"
          "(*DATABASE_BINARY_D3PLOT) · velocity(크기가 가장 큰 초기 속도 · *PART_INERTIA 의 것도 본다 · rows 는 0 이 아닌 속도를 적은 줄 수 · local 은 국소 좌표계 · mixed 는 방향이 10° 넘게 다른 속도가 함께 있나) · imflag(*CONTROL_IMPLICIT_GENERAL — 0 · 6 은 양해다). 카드가 없으면 null, 빈 칸은 0(기본값)이다. 수로 읽지 못한 칸(&변수 따위)은 null 이고 unread 에 있다\",\n"
       << "    \"shares_nodes_with\": \"절점을 함께 쓰는 파트의 PID(50 개까지). 절점 하나를 셋 이상이 쓰면 가장 작은 PID 와의 짝만 적는다 — 빈 목록이면 어느 파트와도 "
          "절점을 나누지 않는다\",\n"
       << "    \"element_kinds\": \"BEAM/DISCRETE/SEATBELT 는 세지 않는다 — 추적 489장·실사용 "
          "1,303장 전수에서 **0장**이라 확정할 근거가 없었다(2026-09-27 실측)\"\n"
       << "  },\n";

    rf << "  \"parts\": [\n";
    for (size_t i = 0; i < parts.size(); ++i) {
        const auto& p = parts[i];
        const bool geomOk = p.geomWhy.empty();
        rf << "    {\n"
           << "      \"pid\": " << p.pid << ",\n"
           << "      \"title\": \"" << mm_jsonEsc(p.title) << "\",\n"
           << "      \"elem_class\": \"" << p.elemClass << "\",\n"
           // ★이 파트의 기하 값을 믿을 수 있나. 플래그만 위(model)에 두면 파트 하나를
           //   읽는 소비자가 못 본다 — ④ 에서 신호가 플랫폼까지 끊겨 있던 것과 같은 자리다.
           << "      \"second_order\": "
           << (mm2ndElform.count(p.pid) ? "true" : "false") << ",\n"
           << "      \"geometry_basis\": "
           << (!geomOk ? std::string("null") : mm2ndElform.count(p.pid) ? std::string("\"corners\"") : std::string("\"nodes\""))
           << ",\n"
           << "      \"geometry_reason\": "
           << (geomOk ? std::string("null") : "\"" + mm_jsonEsc(p.geomWhy) + "\"") << ",\n"
           << "      \"n_elems\": " << p.nElems << ",\n"
           << "      \"bbox_min\": [" << num(p.bbox[0]) << ", " << num(p.bbox[1]) << ", " << num(p.bbox[2]) << "],\n"
           << "      \"bbox_max\": [" << num(p.bbox[3]) << ", " << num(p.bbox[4]) << ", " << num(p.bbox[5]) << "],\n"
           << "      \"area_ext\": " << (geomOk ? num(p.areaExt) : std::string("null")) << ",\n"
           << "      \"volume\": " << (geomOk ? num(p.volume) : std::string("null")) << ",\n"
           << "      \"proj\": "
           << (geomOk ? "{\"x\": " + num(p.proj[0]) + ", \"y\": " + num(p.proj[1]) +
                        ", \"z\": " + num(p.proj[2]) + "}"
                      : std::string("null")) << ",\n"
           // 2차 솔리드도 중간절점까지 세어 정확하다 — 칸이 모자란 카드가 든 파트만 셀 수 없다(못 읽은 칸이 있다)
           << "      \"n_node\": "
           << (mesh.getPartIncompleteSolids().count(p.pid) ? std::string("null") : std::to_string(p.nNode)) << ",\n"
           << "      \"thickness\": " << (p.hasThickness ? num(p.thickness) : std::string("null"))
           << ",\n"
           << "      \"thickness_reason\": "
           << (p.hasThickness ? std::string("null") : "\"" + mm_jsonEsc(p.thicknessWhy) + "\"")
           << ",\n"
           << "      \"mass\": " << (p.hasMass ? num(p.mass) : std::string("null")) << ",\n"
           << "      \"mass_basis\": "
           << (p.hasMass ? "\"" + p.massBasis + "\"" : std::string("null")) << ",\n"
           << "      \"mass_reason\": "
           << (p.hasMass ? std::string("null") : "\"" + mm_jsonEsc(p.massWhy) + "\"") << ",\n"
           << "      \"edge_len\": "
           << (p.hasEdge && geomOk ? "{\"min\": " + num(p.edgeMin) + ", \"p50\": " + num(p.edgeP50) +
                           ", \"max\": " + num(p.edgeMax) + "}"
                         : std::string("null")) << ",\n"
           << "      \"shares_nodes_with\": [";
        {
            size_t k = 0;
            for (int other : sharesNodes[p.pid]) { if (k == 50) break; rf << (k++ ? ", " : "") << other; }
        }
        rf << "],\n"
           << "      \"dt_len\": "
           << (p.dtLen > 0 && geomOk ? "{\"min\": " + num(p.dtLen) + ", \"eid\": " + std::to_string(p.dtEid) + "}" : std::string("null")) << ",\n"
           << "      \"dt_len_reason\": "
           << (p.dtLen > 0 && geomOk ? std::string("null") : "\"" + mm_jsonEsc(geomOk ? p.dtWhy : p.geomWhy) + "\"") << ",\n";
        if (!p.layers.empty()) {
            auto value = [&](double v) { return std::isfinite(v) ? num(v) : std::string("null"); };
            rf << "      \"layers\": [";
            for (size_t k = 0; k < p.layers.size(); ++k) rf << (k ? ", [" : "[") << p.layers[k].mid << ", " << value(p.layers[k].thick) << ", " << value(p.layers[k].angle) << "]";
            rf << "],\n";
        }
        rf << "      \"material\": {\n"
           << "        \"mid\": " << p.mid << ",\n"
           << "        \"kfile\": {";
        kfile(p.kf);
        rf << "},\n";
        if (p.dbm.found) {
            rf << "        \"db\": {\"match_basis\": \"" << p.dbm.basis << "\", "
               << "\"db_mid\": " << p.dbm.dbMid << ", "
               << "\"name\": \"" << mm_jsonEsc(p.dbm.name) << "\", "
               << "\"tag\": \"" << mm_jsonEsc(p.dbm.tag) << "\", "
               << "\"category\": \"" << mm_jsonEsc(p.dbm.category) << "\", "
               << "\"mat_type\": \"" << mm_jsonEsc(p.dbm.matType) << "\", "
               << "\"E_GPa\": " << num(p.dbm.E_GPa) << ", "
               << "\"rho_g_cm3\": " << num(p.dbm.rho_g_cm3) << ", "
               << "\"PR\": " << num(p.dbm.PR) << "}\n";
        } else {
            rf << "        \"db\": null\n";
        }
        rf << "      }\n";
        rf << "    }" << (i + 1 < parts.size() ? "," : "") << "\n";
    }
    rf << "  ],\n";

    rf << "  \"connectivity\": {\n";
    rf << "    \"contact_edges\": [\n";
    for (size_t i = 0; i < edges.size(); ++i) {
        const auto& e = edges[i];
        rf << "      {\"a\": " << e.a << ", \"b\": " << e.b
           << ", \"a_title\": \"" << mm_jsonEsc(partTitle(e.a)) << "\""
           << ", \"b_title\": \"" << mm_jsonEsc(partTitle(e.b)) << "\""
           << ", \"contact\": " << e.contactIndex
           << ", \"cid\": " << (e.cid ? std::to_string(e.cid) : std::string("null"))
           << ", \"type\": \"" << mm_jsonEsc(e.type) << "\""
           << ", \"title\": \"" << mm_jsonEsc(e.title) << "\""
           << ", \"fs\": " << fsText(e.fs) << shloffText(e.shloff) << "}"
           << (i + 1 < edges.size() ? "," : "") << "\n";
    }
    rf << "    ],\n";
    rf << "    \"single_surface\": [\n";
    for (size_t i = 0; i < singles.size(); ++i) {
        const auto& s = singles[i];
        rf << "      {\"contact\": " << s.contactIndex
           << ", \"cid\": " << (s.cid ? std::to_string(s.cid) : std::string("null"))
           << ", \"type\": \"" << mm_jsonEsc(s.type) << "\""
           << ", \"title\": \"" << mm_jsonEsc(s.title) << "\""
           << ", \"pids\": [";
        for (size_t k = 0; k < s.pids.size(); ++k)
            rf << (k ? ", " : "") << s.pids[k];
        rf << "], \"fs\": " << fsText(s.fs) << shloffText(s.shloff) << "}" << (i + 1 < singles.size() ? "," : "") << "\n";
    }
    rf << "    ],\n";
    if (cfg.detect) {
        rf << "    \"geometric_edges\": [\n";
        for (size_t i = 0; i < geoPairs.size(); ++i) {
            const auto& g = geoPairs[i];
            rf << "      {\"a\": " << g.pidA << ", \"b\": " << g.pidB
               << ", \"a_title\": \"" << mm_jsonEsc(partTitle(g.pidA)) << "\""
               << ", \"b_title\": \"" << mm_jsonEsc(partTitle(g.pidB)) << "\""
               << ", \"gap_min\": " << num(g.gapMin)
               << ", \"gap_avg\": " << num(g.gapAvg)
               << ", \"pairs\": " << g.pairCount << "}"
               << (i + 1 < geoPairs.size() ? "," : "") << "\n";
        }
        rf << "    ],\n";
    }
    rf << "    \"shloff_read\": true,\n"
       << "    \"contacts_total\": " << contacts.size() << ",\n"
       << "    \"unresolved_sides\": " << unresolvedSides << ",\n";
    rf << "    \"unresolved_detail\": [\n";
    for (size_t i = 0; i < unresolved.size(); ++i) {
        const auto& u = unresolved[i];
        rf << "      {\"contact\": " << u.contact
           << ", \"cid\": " << (u.cid ? std::to_string(u.cid) : std::string("null"))
           << ", \"type\": \"" << mm_jsonEsc(u.type) << "\""
           << ", \"title\": \"" << mm_jsonEsc(u.title) << "\""
           << ", \"side\": \"" << u.side << "\""
           << ", \"sid\": " << u.sid << ", \"styp\": " << u.styp
           << ", \"why\": \"" << mm_jsonEsc(u.why) << "\"}"
           << (i + 1 < unresolved.size() ? "," : "") << "\n";
    }
    rf << "    ],\n";
    rf << "    \"edges_truncated\": " << (edgesTruncated ? "true" : "false") << "\n";
    rf << "  },\n";
    // ★레시피 덱 반쪽(DF-RL3 · 포털 계약 §3 hwax-modeling-recipe · 사용자 결정 12-19 물음 3 「modelmeta JSON 에 늘 더한다」) — PID 마다 섹션 · 두께 ·
    //   재질 · 접촉 · 연결. deck_sha256 은 덱 닫힘 지문(StepForge 덱 등록과 같은 셈 — 닫힘을 다 못 읽었으면 null). 글자는 이 JSON 의 규칙(mm_jsonEsc)
    {
        const std::string fp = recipeFingerprint;
        const auto half = KooRemapper::recipe::build(rawLines, mesh, KooRemapper::ModelAssembler::sectionDefinitionLines(rawLines));
        // 칸 이름 modeling_recipe — 사용자 결정 12-19 검토 Q7(계약 §3 hwax-modeling-recipe 와 맞고 분석 레시피와 가른다)
        rf << "  \"modeling_recipe\": "
           << KooRemapper::recipe::toJson(half, fp, std::string("dynaforge@") + KooRemapper::kVersion + "+" + KooRemapper::buildCommit(),
                                          [](const std::string& t) { return "\"" + mm_jsonEsc(t) + "\""; })
           << "}\n";
    }
    if (std::string why; !KooRemapper::deck_write::finish(rf, outPath, &why)) {   // 디스크가 차면 잘린 파일을 rc 0 으로 냈다(L-18)
        console.error("[modelmeta] JSON 쓰기가 멈췄다: " + why);
        return 1;
    }

    // ── 콘솔 요약 ──
    console.info("[modelmeta] Parts: " + std::to_string(parts.size()) +
                 ", contacts: " + std::to_string(contacts.size()) +
                 " (edges: " + std::to_string(edges.size()) +
                 ", single_surface: " + std::to_string(singles.size()) +
                 (cfg.detect ? ", geometric: " + std::to_string(geoPairs.size()) : "") + ")");
    int dbHit = 0;
    for (const auto& p : parts) if (p.dbm.found) ++dbHit;
    if (!db.empty())
        console.info("[modelmeta] Material DB match: " + std::to_string(dbHit) + "/" +
                     std::to_string(parts.size()) + " parts");
    if (unresolvedSides) {
        console.warning("[modelmeta] " + std::to_string(unresolvedSides) +
                        " contact side(s) unresolved — 그 면의 파트쌍은 연결도에 없다(까닭: connectivity.unresolved_detail)");
        for (size_t i = 0; i < unresolved.size() && i < 5; ++i)
            console.warning("[modelmeta]   contact " + std::to_string(unresolved[i].contact) + " " +
                            unresolved[i].side + " SID " + std::to_string(unresolved[i].sid) +
                            " (STYP=" + std::to_string(unresolved[i].styp) + "): " + unresolved[i].why);
    }
    console.success("[modelmeta] Report -> " + outPath);
    return 0;
}
