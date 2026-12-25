// C-clip(스프링 접점) 생성 op 구현 — 박스 파트 치환·Castigliano 캘리브레이션·모멘트일치 눌림·INITIAL_STRESS_SHELL 출력.
#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙(들여 쓴 `*` 줄은 데이터 · 3차 6판)
#include "cclip.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/InitialStressCard.h"   // *INITIAL_STRESS_SOLID · _SHELL 카드 1 정본(I10×8)
#include "parser/IdAllocator.h"   // 못 본 자리 · 단정 못 함 경고
#include "assembly/ModelAssembler.h"   // 섹션 번호 · 섹션 묶음 지우기를 쌓인 묶음까지(조립기와 같은 가르기)
#include "parser/NewNodeRefs.h"   // 새 형상 경고(사용자 결정 A4)
#include "parser/MaterialIds.h"   // 재질 번호 공용 훑기(열 재질 · 덧붙임 카드 · 쌓인 묶음 — 2026-11-08)
#include "parser/ElementCardLayout.h"   // deckFieldWidth — 칸 폭 정본
#include "parser/IncludeClosure.h"   // 충돌 코퍼스 — 인클루드 닫힘(정본)
#include "parser/FoamReference.h"   // 기준 형상 카드가 산출의 메시와 맞나
#include "parser/DeckWriter.h"
#include "cli/ConsoleOutput.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "parser/KFileReader.h"
#include "core/Mesh.h"
#include "battery/BatteryWriter.h"
#include "kw_util.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)

#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iomanip>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/cclip]]

using KooRemapper::ConsoleOutput;
using KooRemapper::KFileReader;
using KooRemapper::Mesh;
using KooRemapper::MaterialData;
using KooRemapper::yamlStripComment;

namespace {

// ---------------------------------------------------------------------------
// Config structs
// ---------------------------------------------------------------------------

struct CcProfileCfg {
    double flatBottom = 0.0;   // foot flat length (0 = auto 0.6*L)
    double flatTop    = 0.0;   // contact arm length (0 = auto 0.4*L)
    double radius     = 0.0;   // bend radius (0 = auto min(Harc/2, L-Lb))
    double tipRise    = 0.0;   // contact tip height above arc shoulder (0 = auto = working deflection)
};

struct CcMaterial {
    double E = 131000.0, nu = 0.30, rho = 8.36e-9, sigy = 900.0;  // BeCu defaults
    bool set = false;
};

struct CcCalib {
    bool hasPoint = false;
    double pointDefl = 0.0, pointForce = 0.0;
    std::vector<std::pair<double,double>> curve;   // (deflection, force), ascending
    double operatingDefl = 0.0; bool hasOperatingDefl = false;
    double tolerance = 0.05, tMin = 0.03, tMax = 0.30;
    std::string calibrate = "thickness";           // thickness | modulus
    bool set = false;
};

struct CcRule {
    int pid = 0;
    std::string matchPart;
    bool autoDetect = false;            // find clip parts by name keywords
    std::vector<std::string> keywords;  // optional override of the built-in keyword set
    double freeHeight = 0.0, overtravel = 0.0;
    double width = 0.0, thickness = 0.0;
    CcProfileCfg profile;
    int nArc = 8, nFlat = 2, nWidth = 3, nThick = 2, elform = 16;
    bool matchMass = false;
    std::string axis;          // per-clip override of global axis (press-from side, e.g. "-z")
    std::string open;          // per-clip override of C opening ("+"|"-" along the length axis)
    CcMaterial material;       // per-clip override (material.set)
    CcCalib calib;             // per-clip override (calib.set)
};

struct CcConfig {
    std::string modelFile, outputFile;
    bool flattenIncludes = false;   // `flatten_includes: true` — 인클루드 닫힘을 펼쳐 한 덱으로(2026-10-17)
    std::string mode = "analytic";        // analytic | deck
    std::string attach = "none";          // none | cnrb
    std::string stressOutput = "embed";   // embed | include
    std::string element = "shell";        // shell | solid — clip element type
    std::string axis = "auto";            // auto|[+|-]x|y|z — press-from side (default +)
    std::string open = "+";               // C opening/bulge direction along the length axis
    double attachTol = 0.1;
    bool report = true;
    bool freeOutput = false;   // also emit the un-pressed (as-designed) model
    CcMaterial material;
    CcCalib calib;
    std::vector<CcRule> clips;
    std::string configDir;
};

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

std::string cc_trim(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && std::isspace((unsigned char)s[a])) ++a;
    while (b > a && std::isspace((unsigned char)s[b-1])) --b;
    return s.substr(a, b - a);
}

int cc_indent(const std::string& s) {
    int n = 0; while (n < (int)s.size() && s[n] == ' ') ++n; return n;
}

// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
std::string cc_stripQuotes(const std::string& s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}

bool cc_toBool(const std::string& v) { return v=="true" || v=="yes" || v=="1"; }

// 수 칸 — 값 전체가 수일 때만(사용자 결정 Q3 · U4 · util/YamlComment.h yamlReal · yamlInt — 못 읽거나 빈 값이면 「<키> 를 수로 읽지 못했다」
//   rc 1). 예전엔 std::stod · std::stoi 가 앞머리 수만 읽고(「1,5」 → 1) 못 읽은 값은 기본값으로 떨어뜨렸다(rc 0)
double cc_toD(const std::string& key, const std::string& v) { return KooRemapper::yamlReal(key, v); }
int cc_toI(const std::string& key, const std::string& v) { return KooRemapper::yamlInt(key, v); }

// glob match (*, ?) — copied from ModelAssembler::wildcardMatch (header-private there)
bool cc_wildcardMatch(const std::string& pattern, const std::string& text) {
    size_t p = 0, t = 0, star = std::string::npos, mark = 0;
    while (t < text.size()) {
        if (p < pattern.size() && (pattern[p] == '?' || pattern[p] == text[t])) { ++p; ++t; }
        else if (p < pattern.size() && pattern[p] == '*') { star = p++; mark = t; }
        else if (star != std::string::npos) { p = star + 1; t = ++mark; }
        else return false;
    }
    while (p < pattern.size() && pattern[p] == '*') ++p;
    return p == pattern.size();
}

// inline map "{k: v, k2: {..}, k3: [..]}" → pairs; comma split is {}/[]-depth aware
// so nested flow collections stay intact as values
std::vector<std::pair<std::string,std::string>> cc_parseInlineMap(const std::string& v) {
    std::vector<std::pair<std::string,std::string>> out;
    std::string s = cc_trim(v);
    if (s.size() < 2 || s.front() != '{' || s.back() != '}') return out;
    s = s.substr(1, s.size() - 2);
    std::vector<std::string> items;
    int depth = 0; std::string cur;
    for (char c : s) {
        if (c == '{' || c == '[') ++depth;
        else if (c == '}' || c == ']') --depth;
        if (c == ',' && depth == 0) { items.push_back(cur); cur.clear(); }
        else cur += c;
    }
    if (!cc_trim(cur).empty()) items.push_back(cur);
    for (const auto& item : items) {
        size_t cp = item.find(':');
        if (cp == std::string::npos) continue;
        out.push_back({cc_trim(item.substr(0,cp)), cc_stripQuotes(cc_trim(item.substr(cp+1)))});
    }
    return out;
}

std::string cc_lower(const std::string& s) {
    std::string r = s;
    std::transform(r.begin(), r.end(), r.begin(), [](unsigned char c){ return (char)std::tolower(c); });
    return r;
}

// inline string list "[a, b, \"c d\"]" → items
std::vector<std::string> cc_parseInlineStrList(const std::string& v) {
    std::vector<std::string> out;
    std::string s = cc_trim(v);
    if (s.size() >= 2 && s.front() == '[' && s.back() == ']') s = s.substr(1, s.size() - 2);
    // 칸은 따옴표 밖 쉼표에서만 가르고 칸마다 따옴표를 푼다(공통 규칙 · util/YamlComment.h — 예전엔 쉼표마다 갈랐다 · 2026-12-03)
    for (const std::string& t : KooRemapper::yamlFlowListItems(s))
        if (!t.empty()) out.push_back(t);
    return out;
}

// inline curve "[[d,f],[d,f],...]" → pairs — 항목마다 괄호 목록 꼴 수 둘 [d, f](사용자 결정 Q5 · U4 · yamlRealList — 그 꼴이 아니거나 원소 수가
//   틀리면 「curve 를 수 목록으로 읽지 못했다」 rc 1). 예전엔 수 글자만 골라 짝지어 「[[1x, 2]]」 를 (1, 2) 로 · 홀수 개의 끝 수를 말없이 버렸다
std::vector<std::pair<double,double>> cc_parseInlineCurve(const std::string& v) {
    std::vector<std::pair<double,double>> out;
    const std::string s = cc_trim(v);
    if (s.size() < 2 || s.front() != '[' || s.back() != ']') { KooRemapper::yamlRealList("curve", s, 2); return out; }   // 던진다
    // 바깥 괄호 안을 깊이 0 의 쉼표에서만 가른다(안쪽 [d, f] 의 쉼표는 그 항목의 글자 — cc_parseInlineMap 과 같은 깊이 셈)
    std::vector<std::string> items;
    int depth = 0; std::string cur;
    for (char c : s.substr(1, s.size() - 2)) {
        if (c == '[' || c == '{') ++depth;
        else if (c == ']' || c == '}') --depth;
        if (c == ',' && depth == 0) { items.push_back(cur); cur.clear(); }
        else cur += c;
    }
    if (!cc_trim(cur).empty()) items.push_back(cur);
    for (const std::string& item : items) {
        const std::vector<double> p = KooRemapper::yamlRealList("curve", cc_trim(item), 2);
        out.push_back({p[0], p[1]});
    }
    return out;
}

// 블록 꼴 곡선 점 「- [d, f]」 하나(같은 규칙)
std::pair<double,double> cc_parseCurvePoint(const std::string& v) {
    const std::vector<double> p = KooRemapper::yamlRealList("curve", cc_trim(v), 2);
    return {p[0], p[1]};
}

void cc_applyMaterialKey(CcMaterial& m, const std::string& k, const std::string& v) {
    if      (k == "E")    m.E = cc_toD(k, v);
    else if (k == "nu")   m.nu = cc_toD(k, v);
    else if (k == "rho")  m.rho = cc_toD(k, v);
    else if (k == "sigy") m.sigy = cc_toD(k, v);
    m.set = true;
}

void cc_applyCalibKey(CcCalib& c, const std::string& k, const std::string& v) {
    if (k == "point") {
        for (const auto& kv : cc_parseInlineMap(v)) {
            if (kv.first == "deflection") c.pointDefl = cc_toD(kv.first, kv.second);
            else if (kv.first == "force") c.pointForce = cc_toD(kv.first, kv.second);
        }
        c.hasPoint = true;
    }
    else if (k == "curve")                 c.curve = cc_parseInlineCurve(v);
    else if (k == "operating_deflection") { c.operatingDefl = cc_toD(k, v); c.hasOperatingDefl = true; }
    else if (k == "tolerance")             c.tolerance = cc_toD(k, v);
    else if (k == "calibrate")             c.calibrate = v;
    else if (k == "t_min")                 c.tMin = cc_toD(k, v);
    else if (k == "t_max")                 c.tMax = cc_toD(k, v);
    c.set = true;
}

// ---------------------------------------------------------------------------
// YAML parser (matdb-style minimal parser: rules list + nested sub-blocks)
// ---------------------------------------------------------------------------

bool parseCclipYaml(const std::string& yamlFile, CcConfig& cfg, ConsoleOutput& console) {
    KooRemapper::YamlIn f(yamlFile, {}, {"keywords"});   // 논리 줄 — 여러 줄 값과 여러 줄 목록을 한 줄로 읽는다
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return false; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    size_t lastSlash = yamlFile.find_last_of("/\\");
    if (lastSlash != std::string::npos) cfg.configDir = yamlFile.substr(0, lastSlash);

    // sub-block states: 0=none 1=material 2=calibration (top level)
    int topBlock = 0; int topBlockIndent = 0;
    bool inClips = false; int clipsIndent = 0;
    bool inClipItem = false; int clipItemIndent = 0;
    // clip sub-block: 0=none 1=profile 2=material 3=calibration
    int clipBlock = 0; int clipBlockIndent = 0;
    // calibration sub-sub-block (block-form point:/curve: as emitted by the platform
    // YAML dumper): 0=none 1=point 2=curve — always resolved before any exit logic.
    CcCalib* curCalib = nullptr; int calibSub = 0; int calibSubIndent = 0;

    // D12(2026-12-03) — 자리마다 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard topG("cclip", {"model", "flatten_includes", "output", "mode", "attach", "stress_output", "axis", "open",
        "element", "attach_tol", "report", "free_output", "material", "calibration", "clips"});
    KooRemapper::YamlKeyGuard matG("cclip", {"E", "nu", "rho", "sigy"});
    KooRemapper::YamlKeyGuard calibG("cclip", {"point", "curve", "operating_deflection", "tolerance", "calibrate", "t_min", "t_max"});
    KooRemapper::YamlKeyGuard clipG("cclip", {"pid", "match_part", "auto", "keywords", "free_height", "overtravel", "width", "thickness",
        "n_arc", "n_flat", "n_width", "n_thick", "elform", "match_mass", "axis", "open", "profile", "material", "calibration"});
    KooRemapper::YamlKeyGuard profileG("cclip", {"flat_bottom", "flat_top", "radius", "tip_rise"});
    auto warnKey = [&](KooRemapper::YamlKeyGuard& g, const std::string& k, const std::string& where) {
        if (auto m = g.check(k, where); !m.empty()) console.warning(m);
    };
    auto warnInline = [&](KooRemapper::YamlKeyGuard& g, const std::string& v, const std::string& where) {
        for (const auto& kv : cc_parseInlineMap(v)) warnKey(g, kv.first, where);
    };
    // 묶음 칸(profile · material · calibration)에 낱말을 적으면 멈춘다 — 예전엔 그 칸을 말없이 버렸다(2026-12-23)
    auto isMap = [&](const std::string& at, const std::string& v) {
        if (v.empty() || (v.front() == '{' && v.back() == '}')) return true;
        console.error("[cclip] " + at + " must be a map — { key: value, ... } or indented keys (got '" + v + "')");
        return false;
    };

    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back()=='\r') ln.pop_back();
        int indent = cc_indent(ln);
        std::string tr = cc_trim(ln);
        if (tr.empty() || tr[0]=='#') continue;

        size_t cp0 = tr.find(':');
        std::string key0 = (cp0 == std::string::npos) ? "" : cc_trim(tr.substr(0, cp0));
        // 예전 자체 주석 제거는 이미 trim 된 값 맨 앞 '#' 을 놓쳐 'material:   # 주석' 블록을 조용히 버렸다
        std::string val0 = (cp0 == std::string::npos) ? "" : cc_stripQuotes(yamlStripComment(cc_trim(tr.substr(cp0+1))));

        if (curCalib && calibSub != 0) {
            // YAML sequence items may sit at the SAME indent as their key
            if (calibSub == 2 && tr.substr(0,2) == "- " && indent >= calibSubIndent) {
                curCalib->curve.push_back(cc_parseCurvePoint(yamlStripComment(tr.substr(2))));   // "- [d, f]" — 괄호 목록 꼴 수 둘(Q5 · U4)
                continue;
            }
            if (calibSub == 1 && indent > calibSubIndent) {
                if      (key0 == "deflection") { curCalib->pointDefl = cc_toD(key0, val0); continue; }
                else if (key0 == "force")      { curCalib->pointForce = cc_toD(key0, val0); continue; }
            }
            calibSub = 0;
        }

        if (inClips && indent <= clipsIndent && tr.substr(0,2) != "- ") {
            inClips = false; inClipItem = false; clipBlock = 0;
        }
        if (topBlock != 0 && indent <= topBlockIndent) topBlock = 0;
        if (clipBlock != 0 && (indent <= clipBlockIndent || tr.substr(0,2) == "- ")) clipBlock = 0;

        size_t cp = tr.find(':');
        if (cp == std::string::npos && tr.substr(0,2) != "- ") continue;
        std::string key = key0;
        std::string val = val0;

        if (!inClips) {
            if (topBlock == 1) { warnKey(matG, key, "material 아래"); cc_applyMaterialKey(cfg.material, key, val); continue; }
            if (topBlock == 2) {
                if ((key == "point" || key == "curve") && val.empty()) {
                    curCalib = &cfg.calib; calibSub = (key == "point") ? 1 : 2; calibSubIndent = indent;
                    if (key == "point") cfg.calib.hasPoint = true;
                    cfg.calib.set = true;
                } else { warnKey(calibG, key, "calibration 아래"); cc_applyCalibKey(cfg.calib, key, val); }
                continue;
            }

            if      (key == "model")         cfg.modelFile = val;
            else if (key == "flatten_includes") { bool ok = true; cfg.flattenIncludes = KooRemapper::yamlBoolValue(val, ok); if (!ok) console.warning("flatten_includes 값 「" + val + "」 을 참·거짓으로 읽지 못했다 — true 로 주라(지금은 펼치지 않는다)"); }
            else if (key == "output")        cfg.outputFile = val;
            else if (key == "mode")          cfg.mode = val;
            else if (key == "attach")        cfg.attach = val;
            else if (key == "stress_output") cfg.stressOutput = val;
            else if (key == "axis")          cfg.axis = val;
            else if (key == "open")          cfg.open = val;
            else if (key == "element")       cfg.element = val;
            else if (key == "attach_tol")    cfg.attachTol = cc_toD(key, val);
            else if (key == "report")        cfg.report = cc_toBool(val);
            else if (key == "free_output")   cfg.freeOutput = cc_toBool(val);
            else if (key == "material") {
                if (!isMap(key, val)) return false;
                if (!val.empty()) { warnInline(matG, val, "material 아래"); for (const auto& kv : cc_parseInlineMap(val))
                    cc_applyMaterialKey(cfg.material, kv.first, kv.second); }
                else { topBlock = 1; topBlockIndent = indent; }
            }
            else if (key == "calibration") {
                if (!isMap(key, val)) return false;
                if (!val.empty() && val[0]=='{') { warnInline(calibG, val, "calibration 아래"); for (const auto& kv : cc_parseInlineMap(val))
                    cc_applyCalibKey(cfg.calib, kv.first, kv.second); }
                else { topBlock = 2; topBlockIndent = indent; }
            }
            else if (key == "clips") { inClips = true; clipsIndent = indent; }
            else warnKey(topG, key, "");   // D12
            continue;
        }

        // inside clips list — items may sit AT the key's indent (PyYAML default style)
        int keyIndent = indent;
        if (tr.substr(0,2) == "- " && indent >= clipsIndent) {
            cfg.clips.push_back(CcRule());
            inClipItem = true; clipItemIndent = indent; clipBlock = 0;
            curCalib = nullptr; calibSub = 0;   // rule vector may reallocate
            keyIndent = indent + 2;             // effective indent of the key after "- "
            std::string rest = cc_trim(tr.substr(2));
            size_t rcp = rest.find(':');
            if (rcp != std::string::npos) {
                key = cc_trim(rest.substr(0, rcp));
                val = cc_stripQuotes(yamlStripComment(cc_trim(rest.substr(rcp+1))));
            } else continue;
        } else if (!(inClipItem && indent > clipItemIndent)) {
            continue;
        }

        CcRule& r = cfg.clips.back();
        const std::string at = "clips[" + std::to_string(cfg.clips.size() - 1) + "].";
        if (clipBlock == 1) {   // profile
            if      (key == "flat_bottom") r.profile.flatBottom = cc_toD(key, val);
            else if (key == "flat_top")    r.profile.flatTop = cc_toD(key, val);
            else if (key == "radius")      r.profile.radius = cc_toD(key, val);
            else if (key == "tip_rise")    r.profile.tipRise = cc_toD(key, val);
            else warnKey(profileG, key, "clips[].profile 아래");   // D12
            continue;
        }
        if (clipBlock == 2) { warnKey(matG, key, "clips[].material 아래"); cc_applyMaterialKey(r.material, key, val); continue; }
        if (clipBlock == 3) {
            if ((key == "point" || key == "curve") && val.empty()) {
                curCalib = &r.calib; calibSub = (key == "point") ? 1 : 2; calibSubIndent = keyIndent;
                if (key == "point") r.calib.hasPoint = true;
                r.calib.set = true;
            } else { warnKey(calibG, key, "clips[].calibration 아래"); cc_applyCalibKey(r.calib, key, val); }
            continue;
        }

        if      (key == "pid")         r.pid = cc_toI(key, val);
        else if (key == "match_part")  r.matchPart = val;
        else if (key == "auto")        r.autoDetect = cc_toBool(val);
        else if (key == "keywords")    r.keywords = cc_parseInlineStrList(val);
        else if (key == "free_height") r.freeHeight = cc_toD(key, val);
        else if (key == "overtravel")  r.overtravel = cc_toD(key, val);
        else if (key == "width")       r.width = cc_toD(key, val);
        else if (key == "thickness")   r.thickness = cc_toD(key, val);
        else if (key == "n_arc")       r.nArc = cc_toI(key, val);
        else if (key == "n_flat")      r.nFlat = cc_toI(key, val);
        else if (key == "n_width")     r.nWidth = cc_toI(key, val);
        else if (key == "n_thick")     r.nThick = cc_toI(key, val);
        else if (key == "elform")      r.elform = cc_toI(key, val);
        else if (key == "match_mass")  r.matchMass = cc_toBool(val);
        else if (key == "axis")        r.axis = val;
        else if (key == "open")        r.open = val;
        else if (key == "profile") {
            if (!isMap(at + key, val)) return false;
            if (!val.empty() && val[0]=='{') warnInline(profileG, val, "clips[].profile 아래");
            if (!val.empty() && val[0]=='{') for (const auto& kv : cc_parseInlineMap(val)) {
                if      (kv.first == "flat_bottom") r.profile.flatBottom = cc_toD(kv.first, kv.second);
                else if (kv.first == "flat_top")    r.profile.flatTop = cc_toD(kv.first, kv.second);
                else if (kv.first == "radius")      r.profile.radius = cc_toD(kv.first, kv.second);
                else if (kv.first == "tip_rise")    r.profile.tipRise = cc_toD(kv.first, kv.second);
            }
            else { clipBlock = 1; clipBlockIndent = keyIndent; }
        }
        else if (key == "material") {
            if (!isMap(at + key, val)) return false;
            if (!val.empty() && val[0]=='{') { warnInline(matG, val, "clips[].material 아래"); for (const auto& kv : cc_parseInlineMap(val))
                cc_applyMaterialKey(r.material, kv.first, kv.second); }
            else { clipBlock = 2; clipBlockIndent = keyIndent; }
        }
        else if (key == "calibration") {
            if (!isMap(at + key, val)) return false;
            if (!val.empty() && val[0]=='{') { warnInline(calibG, val, "clips[].calibration 아래"); for (const auto& kv : cc_parseInlineMap(val))
                cc_applyCalibKey(r.calib, kv.first, kv.second); }
            else { clipBlock = 3; clipBlockIndent = keyIndent; }
        }
        else warnKey(clipG, key, "clips[] 항목");   // D12
    }
    return true;
}

// ---------------------------------------------------------------------------
// Box frame (axis-aligned local frame from target part bbox)
// ---------------------------------------------------------------------------

struct CcFrame {
    int iu = 0, iv = 1, iw = 2;         // global axis indices for length/width/compression
    double su = 1, sv = 1, sw = 1;      // axis direction signs (right-handed u,v,w)
    double lo[3] = {0,0,0}, hi[3] = {0,0,0};   // bbox
    double L = 0, W = 0, hInst = 0;     // extents along u, v, w
    bool valid = false;
};

// axisSel: auto | [+|-]x|y|z — the SIDE the mating part presses from (foot on the
// opposite face). openSel: "+"|"-" — C bulge direction along the length axis.
CcFrame deriveBoxFrame(const Mesh& mesh, int pid, const std::string& axisSel,
                       const std::string& openSel, ConsoleOutput& console) {
    CcFrame fr;
    std::set<int> nids;
    for (const auto& [eid, elem] : mesh.getElements()) {
        if (elem.partId != pid) continue;
        for (int i = 0; i < 8; ++i) nids.insert(elem.nodeIds[i]);
    }
    if (nids.empty()) { console.error("[cclip] part " + std::to_string(pid) + " has no solid elements"); return fr; }

    double lo[3] = { 1e300, 1e300, 1e300 }, hi[3] = { -1e300, -1e300, -1e300 };
    for (int nid : nids) {
        const auto* node = mesh.getNode(nid);
        if (!node) continue;
        double p[3] = { node->position.x, node->position.y, node->position.z };
        for (int a = 0; a < 3; ++a) { lo[a] = std::min(lo[a], p[a]); hi[a] = std::max(hi[a], p[a]); }
    }
    double ext[3] = { hi[0]-lo[0], hi[1]-lo[1], hi[2]-lo[2] };

    std::string ax = axisSel;
    double swSign = 1.0;
    if (ax.size() == 2 && (ax[0] == '+' || ax[0] == '-')) {
        if (ax[0] == '-') swSign = -1.0;
        ax = ax.substr(1);
    }
    int iw;
    if      (ax == "x") iw = 0;
    else if (ax == "y") iw = 1;
    else if (ax == "z") iw = 2;
    else if (ax == "auto" || ax.empty()) {
        iw = 0; if (ext[1] < ext[iw]) iw = 1; if (ext[2] < ext[iw]) iw = 2;      // auto: shortest
    } else {
        console.error("[cclip] invalid axis '" + axisSel + "' (expected auto or [+|-]x|y|z)");
        return fr;   // fr.valid stays false
    }

    int a1 = (iw+1)%3, a2 = (iw+2)%3;
    int iu = (ext[a1] >= ext[a2]) ? a1 : a2;    // length = longer of the rest
    int iv = (iu == a1) ? a2 : a1;

    fr.iu = iu; fr.iv = iv; fr.iw = iw;
    fr.sw = swSign;                              // + : pressed from +axis (foot at min face)
    fr.su = (openSel == "-") ? -1.0 : 1.0;       // C bulge toward ±length axis
    // right-handed (u,v,w): e_v = e_w × e_u  → sign via Levi-Civita of (iw,iu,iv)
    auto lc = [](int a, int b, int c) {
        if (a==b || b==c || a==c) return 0;
        return ((b-a+3)%3 == 1) ? 1 : -1;
    };
    fr.sv = fr.sw * fr.su * (double)lc(fr.iw, fr.iu, fr.iv);   // signed e_w x e_u
    for (int a = 0; a < 3; ++a) { fr.lo[a] = lo[a]; fr.hi[a] = hi[a]; }
    fr.L = ext[iu]; fr.W = ext[iv]; fr.hInst = ext[iw];
    fr.valid = (fr.L > 0 && fr.W > 0 && fr.hInst > 0);
    if (!fr.valid)   // 납작한 파트(한 방향 크기 0) — 예전엔 글 없이 rc 1 이었다(검토 D8)
        console.error("[cclip] part " + std::to_string(pid) + " 의 상자 크기가 0 인 방향이 있다(길이 " + std::to_string(fr.L) + " · 폭 " +
                      std::to_string(fr.W) + " · 높이 " + std::to_string(fr.hInst) + ") — 클립 꼴을 셈할 수 없다");
    return fr;
}

// local (x=u, y=v, z=w) → global xyz.  Local origin: min-corner in each signed direction.
void cc_toGlobal(const CcFrame& fr, double x, double y, double z, double out[3]) {
    out[fr.iu] = (fr.su > 0 ? fr.lo[fr.iu] : fr.hi[fr.iu]) + fr.su * x;
    out[fr.iv] = (fr.sv > 0 ? fr.lo[fr.iv] : fr.hi[fr.iv]) + fr.sv * y;
    out[fr.iw] = (fr.sw > 0 ? fr.lo[fr.iw] : fr.hi[fr.iw]) + fr.sw * z;
}

// ---------------------------------------------------------------------------
// C profile + Castigliano calibration + moment-matched pressed shape
// ---------------------------------------------------------------------------

struct CcPt { double x=0, z=0, s=0, theta=0; };

struct CcProfile {
    std::vector<CcPt> pts;   // ordered foot(0) → arc → inclined contact arm → tip (free end)
    int iFootEnd = 0;        // index where foot flat ends (flexible region starts)
    int iLoad = 0;           // load-point index (contact tip = free end = profile apex)
    double Lb = 0, Lt = 0, r = 0, H = 0, rise = 0;
};

// Build free-state profile polyline. Segments: foot flat, (arc | arc+leg+arc) up to the
// shoulder at H-rise, then an inclined contact arm rising to the tip apex at H.
// rise >= working deflection keeps the pressed shoulder below the mating plane
// (real clips carry the contact crown above the shoulder by at least the travel).
bool buildCProfile(double L, double H, double rise, const CcProfileCfg& pc,
                   int nArc, int nFlat, CcProfile& out, std::string& err) {
    double Lb = (pc.flatBottom > 0) ? pc.flatBottom : 0.6 * L;
    double Lt = (pc.flatTop    > 0) ? pc.flatTop    : 0.4 * L;
    if (rise >= H)       { err = "tip_rise >= free height"; return false; }
    double Harc = H - rise;                      // arc shoulder height
    double rMax = std::min(Harc / 2.0, L - Lb);
    double r  = (pc.radius > 0) ? pc.radius : rMax;
    if (r > rMax + 1e-9) {
        err = "radius " + std::to_string(r) + " exceeds fit limit " + std::to_string(rMax);
        return false;
    }
    if (Lb + 1e-9 >= L)  { err = "flat_bottom >= part length"; return false; }
    if (Lt > Lb + 1e-9)  { err = "flat_top > flat_bottom (contact arm would overhang the foot)"; return false; }
    if (r <= 0)          { err = "bend radius <= 0"; return false; }

    out.Lb = Lb; out.Lt = Lt; out.r = r; out.H = H; out.rise = rise;
    auto& P = out.pts;
    P.clear();
    const double PI = 3.14159265358979323846;

    auto addPt = [&](double x, double z, double theta) {
        CcPt p; p.x = x; p.z = z; p.theta = theta;
        if (!P.empty()) {
            double dx = x - P.back().x, dz = z - P.back().z;
            p.s = P.back().s + std::sqrt(dx*dx + dz*dz);
        }
        P.push_back(p);
    };

    // foot flat: (0,0) → (Lb,0), tangent +x (theta=0)
    for (int i = 0; i <= nFlat; ++i) addPt(Lb * i / nFlat, 0.0, 0.0);
    out.iFootEnd = (int)P.size() - 1;

    double legLen = Harc - 2.0 * r;
    if (legLen < 1e-9) {
        // semicircle: center (Lb, Harc/2), phi -90° → +90°, theta = phi + 90°
        for (int i = 1; i <= nArc; ++i) {
            double phi = -PI/2 + PI * i / nArc;
            addPt(Lb + r * std::cos(phi), Harc/2 + r * std::sin(phi), phi + PI/2);
        }
    } else {
        int nq = std::max(2, nArc / 2);
        int nl = std::max(1, nFlat);
        // lower quarter: center (Lb, r), phi -90° → 0°
        for (int i = 1; i <= nq; ++i) {
            double phi = -PI/2 + (PI/2) * i / nq;
            addPt(Lb + r * std::cos(phi), r + r * std::sin(phi), phi + PI/2);
        }
        // vertical leg: (Lb+r, r) → (Lb+r, Harc-r), theta = +90°
        for (int i = 1; i <= nl; ++i) addPt(Lb + r, r + legLen * i / nl, PI/2);
        // upper quarter: center (Lb, Harc-r), phi 0° → +90°
        for (int i = 1; i <= nq; ++i) {
            double phi = (PI/2) * i / nq;
            addPt(Lb + r * std::cos(phi), (Harc - r) + r * std::sin(phi), phi + PI/2);
        }
    }

    // inclined contact arm: (Lb, Harc) → tip (Lb-Lt, H); tangent points -x with +z slope
    double thArm = std::atan2(rise, -Lt);   // in (90°, 180°]
    for (int i = 1; i <= nFlat; ++i)
        addPt(Lb - Lt * i / nFlat, Harc + rise * i / nFlat, thArm);
    out.iLoad = (int)P.size() - 1;          // load at the tip apex
    return true;
}

// Unit-load bending moment m(s) = xL - x(s) on the flexible path [iFootEnd .. iLoad], else 0.
double cc_unitMoment(const CcProfile& pr, int i) {
    if (i < pr.iFootEnd || i > pr.iLoad) return 0.0;
    return pr.pts[pr.iLoad].x - pr.pts[i].x;
}

// J = ∫ m(s)^2 ds  (trapezoid over flexible path)
double cc_momentIntegralJ(const CcProfile& pr) {
    double J = 0.0;
    for (int i = pr.iFootEnd; i < pr.iLoad; ++i) {
        double m0 = cc_unitMoment(pr, i), m1 = cc_unitMoment(pr, i+1);
        double ds = pr.pts[i+1].s - pr.pts[i].s;
        J += 0.5 * (m0*m0 + m1*m1) * ds;
    }
    return J;
}

// Pressed shape: theta_def(s) = theta_free(s) + c * Kcum(s), integrate positions from foot.
// Kcum = cumulative unit-load curvature ∫ m/(EI) ds.  Returns profile max height (fit criterion).
std::vector<CcPt> cc_deformProfile(const CcProfile& pr, double c, double EI, double* maxZ) {
    const auto& P = pr.pts;
    int n = (int)P.size();
    std::vector<double> Kcum(n, 0.0);
    for (int i = 1; i < n; ++i) {
        double km0 = cc_unitMoment(pr, i-1) / EI, km1 = cc_unitMoment(pr, i) / EI;
        double ds = P[i].s - P[i-1].s;
        Kcum[i] = Kcum[i-1] + 0.5 * (km0 + km1) * ds;
    }
    // chord-rotation reconstruction: rotate each FREE segment chord by the cumulative
    // curvature change at its midpoint — reproduces the free polyline exactly at c=0
    // (theta-integration would drift at profile kinks).
    std::vector<CcPt> D(n);
    D[0] = P[0];
    D[0].theta = P[0].theta + c * Kcum[0];
    for (int i = 1; i < n; ++i) {
        double dx = P[i].x - P[i-1].x, dz = P[i].z - P[i-1].z;
        double len = std::sqrt(dx*dx + dz*dz);
        double alpha = std::atan2(dz, dx) + c * 0.5 * (Kcum[i-1] + Kcum[i]);
        D[i].x = D[i-1].x + len * std::cos(alpha);
        D[i].z = D[i-1].z + len * std::sin(alpha);
        D[i].s = P[i].s;
        D[i].theta = P[i].theta + c * Kcum[i];
    }
    if (maxZ) {
        double mz = -1e300;
        for (const auto& p : D) mz = std::max(mz, p.z);
        *maxZ = mz;
    }
    return D;
}

// Solve scale c so the pressed profile's max height == hTarget.
// maxZ(c) is piecewise smooth (max over points) — expand along the pressing
// direction, then bisect (robust against the max() kink).
double cc_solvePressScale(const CcProfile& pr, double EI, double Fwork, double hTarget,
                          ConsoleOutput& console) {
    double step = std::max(1e-6, std::fabs(Fwork));
    double zPlus = 0, zMinus = 0;
    cc_deformProfile(pr, +step, EI, &zPlus);
    cc_deformProfile(pr, -step, EI, &zMinus);
    double dir = (zPlus < zMinus) ? +1.0 : -1.0;

    double z0 = 0; cc_deformProfile(pr, 0.0, EI, &z0);
    if (z0 <= hTarget) return 0.0;   // already fits (shouldn't happen: H_free > h_inst)

    double lo = 0.0, hi = dir * step, zhi = 0;
    cc_deformProfile(pr, hi, EI, &zhi);
    int guard = 0;
    while (zhi > hTarget && ++guard <= 24) { hi *= 2.0; cc_deformProfile(pr, hi, EI, &zhi); }
    if (zhi > hTarget) {
        console.warning("[cclip] pressed-shape solve could not reach target height (residual " +
                        std::to_string(zhi - hTarget) + " mm) — check tip_rise vs deflection");
        return hi;
    }
    for (int it = 0; it < 80; ++it) {
        double mid = 0.5 * (lo + hi), zm = 0;
        cc_deformProfile(pr, mid, EI, &zm);
        if (zm > hTarget) lo = mid; else hi = mid;
        if (std::fabs(zm - hTarget) < 1e-10 * std::max(1.0, std::fabs(hTarget))) { hi = mid; break; }
    }
    double zf = 0; cc_deformProfile(pr, hi, EI, &zf);
    if (std::fabs(zf - hTarget) > 1e-4 * std::max(1.0, pr.H))
        console.warning("[cclip] pressed-shape solve residual " + std::to_string(zf - hTarget) + " mm");
    return hi;
}

// ---------------------------------------------------------------------------
// Raw K-file line splicing (matswap patterns, localized as cc_*)
// ---------------------------------------------------------------------------

// 모델 덱(과 그 인클루드)의 10 칸 카드 폭 — LONG(20 칸)이면 20. runCclip 이 주 덱에서 한 번 정한다(2026-11-22 · 예전엔 늘 10 이라
// 「*PART line for pid 2 not found」 로 멈췄다)
static int cc_cw = 10;

int cc_scanMaxId(const std::vector<std::string>& lines, const std::string& prefix) {
    int maxId = 0;
    bool active = false, hasTitle = false, titleDone = false;
    for (const auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            std::string up = kw_upper(tr);
            if (up.rfind(prefix,0)==0) {
                active = true;
                hasTitle = (up.find("_TITLE") != std::string::npos);
                titleDone = !hasTitle;
            } else active = false;
            continue;
        }
        if (!active || tr[0]=='$') continue;
        if (!titleDone) { titleDone = true; continue; }
        auto toks = kw_tok10(ln, cc_cw);
        if (!toks.empty()) { try { int id = std::stoi(toks[0]); if (id > maxId) maxId = id; } catch(...){} }
        active = false;
    }
    return maxId;
}

// 충돌 검사 코퍼스 = 주 덱 줄 + **인클루드 닫힘 전부**의 줄. 새 SECID·MID·SET·CNRB 번호가 인클루드에
// 이미 있는 번호와 겹치지 않게 한다(차례는 상관없다 — 최대값을 셀 뿐이다).
//
// ⚠ 예전 구현은 따로 읽었고 셋이 틀렸다(재현 — 둘 다 새 SECID 를 인클루드의 것과 **같은 3** 으로 냈다).
//   · 한 `*INCLUDE` 카드의 **첫 이름만** 읽었다 — 매뉴얼은 이름 카드를 여러 장 받는다(Vol_I 179253)
//   · 하위 폴더 이름(`sub/x.k`)을 덱 폴더가 아니라 **작업 폴더** 기준으로 풀었다
//   · 한 단계만 따라갔고, `*INCLUDE_TRANSFORM` 파일을 오프셋 없이 코퍼스에 넣었다
//   지금은 정본(`include_closure`)으로 읽는다. 못 읽은 것·따라가지 않은 것은 `unopened` 로 돌려준다.
std::vector<std::string> cc_collectScanLines(const std::vector<std::string>& lines,
                                             const std::string& modelPath,
                                             std::vector<std::string>* unopened = nullptr,
                                             KooRemapper::include_closure::Closure* closureOut = nullptr) {
    const auto c = KooRemapper::include_closure::read(modelPath, lines);
    if (closureOut) *closureOut = c;   // 노드·요소를 같은 닫힘에서 세려고(`readerMax`)
    std::vector<std::string> all = lines;
    for (const auto& f : c.files) all.insert(all.end(), f.lines.begin(), f.lines.end());
    if (unopened) {
        for (const auto& u : c.unresolved) unopened->push_back(u.name + "(" + u.why + ")");
        for (const auto& n : c.notFollowed)
            unopened->push_back(n.keyword + (n.name.empty() ? "" : " " + n.name) + "(따라가지 않았다)");
        if (c.depthCut) unopened->push_back("(인클루드 깊이 상한)");
    }
    return all;
}

// max PID over all *PART variants (plain *PART carries a title line too, which
// cc_scanMaxId would misread — this scanner always skips one title line)
int cc_scanMaxPartId(const std::vector<std::string>& lines) {
    int maxId = 0;
    bool inPart = false, titleDone = false;
    for (const auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(ln)) { inPart = (kw_upper(tr).rfind("*PART",0)==0); titleDone = false; continue; }
        if (!inPart || tr[0]=='$') continue;
        if (!titleDone) { titleDone = true; continue; }
        auto toks = kw_tok10(ln, cc_cw);
        if (!toks.empty()) { try { maxId = std::max(maxId, std::stoi(toks[0])); } catch(...){} }
        titleDone = false;
    }
    return maxId;
}

struct CcPartLine { int lineIdx = -1; int secid = 0, mid = 0, hgid = 0; };

CcPartLine cc_findPartLine(const std::vector<std::string>& lines, int targetPid) {
    CcPartLine info;
    bool inPart = false, titleDone = false;
    for (int i = 0; i < (int)lines.size(); ++i) {
        std::string tr = kw_trim(lines[i]);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(lines[i])) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            std::string up = kw_upper(tr);
            inPart = (up.rfind("*PART",0)==0);   // any *PART variant (TITLE/CONTACT/INERTIA...)
            titleDone = false; continue;
        }
        if (!inPart || tr[0]=='$') continue;
        if (!titleDone) { titleDone = true; continue; }
        auto toks = kw_tok10(lines[i], cc_cw);
        if (toks.size() >= 3) {
            try {
                if (std::stoi(toks[0]) == targetPid) {
                    info.lineIdx = i;
                    info.secid = std::stoi(toks[1]);
                    info.mid = std::stoi(toks[2]);
                    if (toks.size() >= 5 && !toks[4].empty()) info.hgid = std::stoi(toks[4]);
                    return info;
                }
            } catch(...) {}
        }
        titleDone = false;
    }
    return info;
}

bool cc_idShared(const std::vector<std::string>& lines, int fieldIdx, int targetId, int excludePid) {
    bool inPart = false, titleDone = false;
    for (const auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (tr.empty()) continue;
        if (KooRemapper::deckscan::isKeywordLine(ln)) {   // 1열 규칙(리더와 같다 — 들여 쓴 `*` 줄은 데이터 · 3차 6판)
            std::string up = kw_upper(tr);
            inPart = (up.rfind("*PART",0)==0);   // any *PART variant (TITLE/CONTACT/INERTIA...)
            titleDone = false; continue;
        }
        if (!inPart || tr[0]=='$') continue;
        if (!titleDone) { titleDone = true; continue; }
        auto toks = kw_tok10(ln, cc_cw);
        if ((int)toks.size() > fieldIdx) {
            try {
                int pid = std::stoi(toks[0]);
                if (pid != excludePid && std::stoi(toks[fieldIdx]) == targetId) return true;
            } catch(...) {}
        }
        titleDone = false;
    }
    return false;
}

// Remove *ELEMENT_SOLID elements whose PID is in pids — 카드 경계는 정본 걸음(`forEachElementCard` — 공용 리더의 카드 자리)이 정한다
// (2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」). 예전 걸음은 줄마다 공백 토큰 수로 갈라 `_ORTHO` 의 방향 줄 둘 · 20 절점
// 카드의 둘째 절점 줄을 남겼다(그 블록에 고아 줄이 든 덱 · rc 0 — 지운 수는 맞아 아래 대조를 지났다). 줄 수를 모르는 블록은 손대지
// 않는다(부르는 쪽의 수 대조가 거절한다). Drops the keyword line too if its block becomes empty.
// Returns removed ELEMENT count — the caller cross-checks it against the parsed mesh.
int cc_removeSolidElements(std::vector<std::string>& lines, const std::set<int>& pids) {
    std::vector<bool> rm(lines.size(), false);
    int removed = 0;
    std::vector<size_t> kwOf(lines.size(), 0);   // 줄 → 그 줄이 든 블록의 키워드 줄
    for (size_t i = 0, k = 0; i < lines.size(); ++i) {
        if (KooRemapper::deckscan::isKeywordLine(lines[i])) k = i;
        kwOf[i] = k;
    }
    std::map<size_t, std::pair<int, int>> blocks;   // 솔리드 블록 키워드 줄 → (남는 카드, 지운 카드)
    KooRemapper::forEachElementCard(lines, [&](const KooRemapper::ElementCardView& c) {
        if (c.family != KooRemapper::ElemFamily::SOLID) return;
        auto& b = blocks[kwOf[c.line]];
        if (!pids.count(c.pid)) { ++b.first; return; }
        for (size_t o : *c.own) rm[o] = true;
        ++b.second;
        ++removed;
    }, [&](size_t i, const std::string&) { ++blocks[kwOf[i]].first; });
    for (const auto& [kwLine, kr] : blocks) {
        if (kr.first != 0 || kr.second == 0) continue;
        rm[kwLine] = true;
        for (size_t k = kwLine + 1; k < lines.size() && !KooRemapper::deckscan::isKeywordLine(lines[k]); ++k) rm[k] = true;   // drop leftover comments too
    }
    std::vector<std::string> out;
    out.reserve(lines.size());
    for (size_t i = 0; i < lines.size(); ++i) if (!rm[i]) out.push_back(lines[i]);
    lines = std::move(out);
    return removed;
}

std::string cc_updatePartLine(const std::string& ln, int newSecid, int newMid) {
    std::string r = ln;
    r = kw_setField(r, cc_cw, cc_cw, std::to_string(newSecid));       // 카드 폭으로(LONG 이면 20)
    r = kw_setField(r, 2 * cc_cw, cc_cw, std::to_string(newMid));
    return r;
}

// ---------------------------------------------------------------------------
// Card writers (formats copied from ModelAssembler / BatteryMaterials / BatteryControl)
// ---------------------------------------------------------------------------

struct CcStressRow { double top[6]; double bot[6]; };   // xx yy zz xy yz zx

void cc_writeInitialStressShell(std::ostream& out,
                                const std::vector<std::pair<int,const CcStressRow*>>& rows) {
    out << "*INITIAL_STRESS_SHELL\n";
    out << std::scientific << std::setprecision(3);
    bool first = true;
    for (const auto& [eid, sr] : rows) {
        if (first) out << KooRemapper::initial_stress::shellCard1Comment() << "\n";
        out << KooRemapper::initial_stress::shellCard1(eid) << "\n";   // I10×8 — InitialStressCard.h
        if (first) { out << "$#     T     sigxx     sigyy     sigzz     sigxy     sigyz     sigzx       eps\n"; first = false; }
        out << std::setw(10) << -1.0;
        for (int k = 0; k < 6; ++k) out << std::setw(10) << sr->bot[k];
        out << std::setw(10) << 0.0 << "\n";
        out << std::setw(10) << 1.0;
        for (int k = 0; k < 6; ++k) out << std::setw(10) << sr->top[k];
        out << std::setw(10) << 0.0 << "\n";
    }
    out.unsetf(std::ios::scientific);
}

void cc_writeInitialStressSolid(std::ostream& out,
                                const std::vector<std::pair<int,std::array<double,6>>>& rows) {
    out << "*INITIAL_STRESS_SOLID\n";
    out << std::scientific << std::setprecision(3);
    bool first = true;
    for (const auto& [eid, s] : rows) {
        if (first) out << KooRemapper::initial_stress::card1Comment() << "\n";
        out << KooRemapper::initial_stress::card1(eid) << "\n";   // I10×8 — InitialStressCard.h
        if (first) { out << "$#  sigxx     sigyy     sigzz     sigxy     sigyz     sigxz       eps\n"; first = false; }
        for (int k = 0; k < 6; ++k) out << std::setw(10) << s[k];
        out << std::setw(10) << 0.0 << "\n";
    }
    out.unsetf(std::ios::scientific);
}

void cc_writeMatElastic(std::ostream& out, int mid, double rho, double E, double nu,
                        const std::string& name) {
    char buf[128];
    out << "*MAT_ELASTIC_TITLE\n" << name << "\n"
        << "$#   mid        ro         e        pr\n";
    snprintf(buf, sizeof(buf), "%10d%10s%s%s\n", mid, bat::sciField(rho).c_str(), kw_realKeep(E, "%10.1f").c_str(), kw_realKeep(nu, "%10.4f").c_str());
    out << buf;
}

void cc_writeMatRigid(std::ostream& out, int mid, double rho, double E, double nu,
                      int cmo, int con1, int con2, const std::string& name) {
    char buf[160];
    out << "*MAT_RIGID_TITLE\n" << name << "\n"
        << "$#   mid        ro         e        pr\n";
    snprintf(buf, sizeof(buf), "%10d%10s%10.1f%10.4f\n", mid, bat::sciField(rho).c_str(), E, nu);
    out << buf;
    snprintf(buf, sizeof(buf), "%10.1f%10d%10d\n", (double)cmo, con1, con2);
    out << buf;
    out << "       0.0       0.0       0.0\n";
}

void cc_writeSpcSet(std::ostream& out, int nsid) {
    out << "*BOUNDARY_SPC_SET\n"
        << "$#    nsid     cid      dofx    dofy    dofz   dofrx   dofry   dofrz\n";
    char buf[128];
    snprintf(buf, sizeof(buf), "%10d%10d%10d%10d%10d%10d%10d%10d\n", nsid, 0, 1, 1, 1, 1, 1, 1);
    out << buf;
}

void cc_writeBpmRigid(std::ostream& out, int pid, int dof, int lcid) {
    out << "*BOUNDARY_PRESCRIBED_MOTION_RIGID\n"
        << "$#     pid     dof     vad    lcid        sf     vid   death   birth\n";
    char buf[160];
    snprintf(buf, sizeof(buf), "%10d%10d%10d%10d%10.1f%10d%10s%10s\n",
             pid, dof, 2, lcid, 1.0, 0, "1.0E28", "0.0");
    out << buf;
}

void cc_writeContactNodesToSurface(std::ostream& out, int ssid, int msid) {
    out << "*CONTACT_AUTOMATIC_NODES_TO_SURFACE\n"
        << "$#    ssid    msid     sstyp   mstyp  sboxid  mboxid     spr     mpr\n";
    char buf[160];
    snprintf(buf, sizeof(buf), "%10d%10d%10d%10d%10d%10d%10d%10d\n", ssid, msid, 4, 3, 0, 0, 0, 0);
    out << buf;
    out << "$#      fs      fd        dc      vc     vdc  penchk      bt      dt\n";
    snprintf(buf, sizeof(buf), "%10.2f%10.2f%10.1f%10.1f%10.1f%10d%10.1f%10s\n",
             0.2, 0.2, 0.0, 0.0, 0.0, 0, 0.0, "1.0E20");
    out << buf;
    // Card 3: SFS SFM SST MST — SST/MST=0.0 keeps the element contact thickness
    // (a nonzero value would OVERRIDE it and cause spurious initial penetration)
    out << "$#     sfs       sfm       sst       mst\n";
    out << "       1.0       1.0       0.0       0.0\n";
}

// ---------------------------------------------------------------------------
// Per-clip build result
// ---------------------------------------------------------------------------

struct CcBuilt {
    int pid = 0;
    std::string partTitle;
    int newSecid = 0, newMid = 0;
    double t = 0, E = 0, kTarget = 0, kAchieved = 0, relErr = 0;
    double Fwork = 0, deltaWork = 0, freeHeight = 0, hInst = 0;
    double J = 0, sigMax = 0, sigy = 0;
    double massBox = 0, massClip = 0;
    double stripWidth = 0; char axisChar = 'z'; char pressSign = '+'; char openSign = '+';
    double lsqSlope = 0, curveMaxResid = 0; bool usedCurve = false;
    int orphanNodes = 0, nNodes = 0, nElems = 0;
    std::string nodeCards, freeNodeCards, shellCards, sectionCard, matCard, attachCards;
    std::vector<std::pair<int,CcStressRow>> stress;              // shell: eid → top/bot rows
    std::vector<std::pair<int,std::array<double,6>>> stressSolid; // solid: eid → sigma[6]
    bool isSolid = false;
    std::string deckFile;
};

std::string cc_jsonEsc(const std::string& s) {
    std::string r;
    for (char c : s) { if (c=='"' || c=='\\') { r += '\\'; } r += c; }
    return r;
}

} // namespace

// ---------------------------------------------------------------------------
// runCclip
// ---------------------------------------------------------------------------

int runCclip(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("cclip", tabLine));
            return 1;
        }
    }
    CcConfig cfg;
    if (!parseCclipYaml(yamlFile, cfg, console)) return 1;

    if (cfg.modelFile.empty())  { console.error("[cclip] 'model' not specified"); return 1; }
    if (cfg.outputFile.empty()) { console.error("[cclip] 'output' not specified"); return 1; }
    if (cfg.clips.empty())      { console.error("[cclip] 'clips' rules not specified"); return 1; }
    if (cfg.mode != "analytic" && cfg.mode != "deck") { console.error("[cclip] mode must be analytic|deck"); return 1; }
    if (cfg.stressOutput != "embed" && cfg.stressOutput != "include") { console.error("[cclip] stress_output must be embed|include"); return 1; }
    if (cfg.element != "shell" && cfg.element != "solid") { console.error("[cclip] element must be shell|solid"); return 1; }
    // attach · open · calibrate 도 모르는 낱말이면 멈춘다(사용자 결정 2026-12-23) — 예전엔 발을 안 붙인 클립 · + 쪽으로 벌어진 클립 · 두께 맞춤을 rc 0 으로 냈다
    {
        auto word = [&](const std::string& at, const std::string& v, const char* a, const char* b) {
            if (v == a || v == b) return true;
            console.error("[cclip] " + at + " must be " + a + "|" + b + " (got '" + v + "')");
            return false;
        };
        if (!word("attach", cfg.attach, "none", "cnrb") || !word("open", cfg.open, "+", "-") ||
            !word("calibration.calibrate", cfg.calib.calibrate, "thickness", "modulus")) return 1;
        for (size_t i = 0; i < cfg.clips.size(); ++i) {
            const std::string at = "clips[" + std::to_string(i) + "].";
            const CcRule& r = cfg.clips[i];
            if (!r.open.empty() && !word(at + "open", r.open, "+", "-")) return 1;   // 빈 글은 전역을 따른다
            if (!word(at + "calibration.calibrate", r.calib.calibrate, "thickness", "modulus")) return 1;
        }
    }

    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(cfg.configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    std::string modelPath = resolvePath(cfg.modelFile);
    std::string outPrefix = cfg.outputFile;
    if (outPrefix.size() > 2 && outPrefix.substr(outPrefix.size()-2) == ".k")
        outPrefix = outPrefix.substr(0, outPrefix.size()-2);
    std::string outPath = resolvePath(outPrefix + ".k");
    std::string outPrefixPath = resolvePath(outPrefix);

    console.info("[cclip] Model: " + cfg.modelFile);
    console.info("[cclip] Mode: " + cfg.mode + ", stress_output: " + cfg.stressOutput + ", attach: " + cfg.attach);
    // ★`flatten_includes`(2026-10-17) — 인클루드 닫힘을 펼친 덱(주 덱 옆 임시 파일)을 읽고 고친다 · 산출은 홀로 선다
    const std::string modelOrig = modelPath;
    KooRemapper::include_closure::FlatDeck flat;
    if (cfg.flattenIncludes) {
        std::string why;
        if (!flat.make(modelPath, why)) { console.error("[cclip] flatten_includes: " + why); return 1; }
        if (flat.active()) {
            console.info("[cclip] flatten_includes: 인클루드 " + std::to_string(flat.files()) +
                         "개를 펼쳐 한 덱으로 고친다 — 산출은 홀로 선다");
            modelPath = flat.path();
        }
    }

    // Parse mesh (nodes/elements/parts/materials)
    KFileReader reader;
    Mesh mesh;
    try { mesh = reader.readFile(modelPath); }
    catch (const std::exception& e) { console.error("[cclip] read failed: " + std::string(e.what())); return 1; }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(mesh); !w.empty()) console.warning("[cclip] " + w);
    console.info("[cclip] Parsed: " + std::to_string(mesh.getNodes().size()) + " nodes, " +
                 std::to_string(mesh.getElements().size()) + " elements, " +
                 std::to_string(mesh.getPartCount()) + " parts");

    // Raw lines (for splice — preserves unparsed keywords)
    std::vector<std::string> lines;
    {
        std::ifstream mf(modelPath);
        if (!mf.is_open()) { console.error("[cclip] cannot open model: " + modelPath); return 1; }
        KooRemapper::yamlSkipBOM(mf);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
        std::string ln;
        while (std::getline(mf, ln)) { if (!ln.empty() && ln.back()=='\r') ln.pop_back(); lines.push_back(ln); }
    }

    // Resolve rule targets → ordered pid list
    std::vector<std::pair<int,const CcRule*>> targets;
    std::set<int> seen;
    for (const auto& r : cfg.clips) {
        if (r.pid > 0) {
            if (mesh.getParts().count(r.pid) == 0) {
                // 인클루드 안에 있으면 까닭과 길을 말한다(고쳐 쓰는 op 은 주 덱만 고친다)
                const std::string inc = KooRemapper::include_closure::partFile(
                    KooRemapper::include_closure::read(modelPath, lines), r.pid);
                if (!inc.empty())
                    console.error("[cclip] pid " + std::to_string(r.pid) + " 의 *PART 가 인클루드 「" + inc + "」 안에 있다 — "
                                  "고쳐 쓰는 op 은 주 덱만 고친다. `flatten_includes: true` 를 주면 닫힘을 펼쳐 한 덱으로 고친다");
                else
                    console.error("[cclip] pid " + std::to_string(r.pid) + " not found");
                return 1;
            }
            if (seen.insert(r.pid).second) targets.push_back({r.pid, &r});
        } else if (!r.matchPart.empty()) {
            bool any = false;
            for (const auto& [pid, part] : mesh.getParts()) {
                if (cc_wildcardMatch(r.matchPart, part.name)) {
                    if (seen.insert(pid).second) { targets.push_back({pid, &r}); any = true; }
                }
            }
            if (!any) console.warning("[cclip] match_part '" + r.matchPart + "' matched no parts");
        } else if (r.autoDetect) {
            // detect clip parts by name keyword (spring contacts are conventionally named);
            // only parts that actually have elements are eligible. Reported, never silent.
            static const std::vector<std::string> DEF = {
                "clip", "cclip", "contact", "spring", "gnd", "ground", "shield", "finger", "pogo"};
            const auto& kws = r.keywords.empty() ? DEF : r.keywords;
            std::set<int> withEls;
            for (const auto& [eid, el] : mesh.getElements()) withEls.insert(el.partId);
            int hits = 0;
            for (const auto& [pid, part] : mesh.getParts()) {
                if (!withEls.count(pid)) continue;
                std::string title = cc_lower(part.name);
                bool kw = false;
                for (const auto& k : kws) if (title.find(cc_lower(k)) != std::string::npos) { kw = true; break; }
                if (kw && seen.insert(pid).second) {
                    targets.push_back({pid, &r}); ++hits;
                    console.info("[cclip] auto-detected clip: PID " + std::to_string(pid) + " '" + part.name + "'");
                }
            }
            if (!hits) console.warning("[cclip] auto: no parts matched clip keywords "
                                       "(name them clip/contact/spring/gnd/shield or set pid/match_part/keywords)");
        } else {
            console.error("[cclip] clip rule needs pid, match_part, or auto"); return 1;
        }
    }
    if (targets.empty()) { console.error("[cclip] no target parts resolved"); return 1; }
    // ★새 형상 경고(사용자 결정 A4 · 12-19) — 바꿀 파트의 절점이 목록 세트 · IV · SPC 줄에 있었나(클립 절점은 넣지 않는다 · 끝에 한 줄)
    KooRemapper::newnoderefs::SourceRefs a4Refs;
    {
        std::set<int> tp;
        for (const auto& t : targets) tp.insert(t.first);
        std::vector<int> src;
        for (const auto& [eid, el] : mesh.getElements()) if (tp.count(el.partId)) mesh.forEachElementNode(el, [&](int n) { src.push_back(n); });
        a4Refs = KooRemapper::newnoderefs::sourceRefs({{&lines, true, "deck"}}, KooRemapper::deckFieldWidth(lines), src);
    }
    console.info("[cclip] Targets: " + std::to_string(targets.size()) + " part(s)");
    // ★쓰기 관문(2026-11-07 · output_guard) — 본 덱 · dynain · _free.k · 보고 · 검증용 압축 덱이 설정 · 모델 · 그 인클루드와 같은
    //   파일이면 쓰기 전에 거절한다(예: model `X_free.k` + output `X` 면 _free.k 가 모델을 덮었다)
    {
        std::vector<std::string> writes{outPath};
        if (cfg.stressOutput != "embed") writes.push_back(outPrefixPath + ".dynain");
        if (cfg.freeOutput) writes.push_back(outPrefixPath + "_free.k");
        if (cfg.report) writes.push_back(outPrefixPath + "_cclip_report.json");
        if (cfg.mode == "deck")
            for (const auto& t : targets) writes.push_back(outPrefixPath + "_cclip_deck_" + std::to_string(t.first) + ".k");
        if (KooRemapper::output_guard::refuse("cclip", writes, KooRemapper::output_guard::configAndModel(yamlFile, modelOrig), console)) return 1;
    }

    // ID bases — raw-scan over model lines PLUS the whole *INCLUDE closure,
    // covering keywords KFileReader may not track (and include-file id spaces)
    std::vector<std::string> unopenedIncludes;
    KooRemapper::include_closure::Closure inclClosure;
    std::vector<std::string> scanLines = cc_collectScanLines(lines, modelPath, &unopenedIncludes, &inclClosure);
    // 새 노드·요소 카드를 **이 덱의 칸 폭**으로 쓴다(정본 `deckFieldWidth`). 예전에는 `bat::` 도우미가
    // `%8d` 로 박혀 있어 i10 덱에 8칸 노드·셸을 끼웠다 — LS-DYNA 는 10칸으로 읽어 넷째 칸이 `61      62`
    // 가 된다(i10 폭 훑기 실측). 우리 `info` 는 공백 토큰을 먼저 보는 관대한 리더라 그것을 못 잡았다.
    // 독립 압축 덱(`dk`)은 자기 `*KEYWORD`(표준)를 달므로 8 그대로다.
    const int ccFw = KooRemapper::deckFieldWidth(lines);
    cc_cw = ccFw >= 20 ? 20 : 10;   // 10 칸 카드의 칸 폭
    // 이 op 은 인클루드를 **실제로 읽는다**(닫힘 전부 — 중첩 포함). 세트·파트·섹션·재질은 위 코퍼스로,
    // 노드·요소는 같은 닫힘을 주 덱과 같은 리더로 센다(2026-10-16 — 예전에는 노드·요소만 이 덱 안이었다).
    const auto inclReaderMax = KooRemapper::include_closure::readerMax(lines, inclClosure);
    KooRemapper::ids::warnUnsure(console, inclReaderMax.unsure);
    if (!unopenedIncludes.empty()) {
        std::string names;
        for (size_t k = 0; k < unopenedIncludes.size() && k < 8; ++k)
            names += (k ? ", " : "") + unopenedIncludes[k];
        if (unopenedIncludes.size() > 8) names += ", …";
        console.warning("*INCLUDE " + std::to_string(unopenedIncludes.size()) +
                        "개를 열지 못했거나 따라가지 않았습니다 — 그 파일의 ID 는 충돌 검사에 안 들어갔습니다");
        console.println("  열지 못한 파일: " + names);
    }
    // 스칼라 절점(`*NODE_SCALAR` — 리더가 담지 않는다)의 번호 위로도 — 번호는 `*NODE` 와 겹치면 안 된다(셋째 묶음)
    // 커서는 long long 으로 센다 — 최대값이 정수 상한이면 `+ 1` 이 넘쳐 음수 번호를 냈다(2026-11-22 · 보고의 new_mid · new_secid
    // -2147483648). 끝 번호가 상한을 넘으면 산출을 쓰기 전에 멈춘다(아래 「정수 상한」)
    long long nextNid  = (long long)std::max({mesh.getMaxNodeId(), inclReaderMax.node, KooRemapper::scalarNodeMaxId(lines)}) + 1;
    const long long nextNid0 = nextNid;   // 이 실행이 낸 클립 절점 수(새 형상 경고 A4)
    long long nextEid  = (long long)std::max(mesh.getMaxElementId(), inclReaderMax.elem) + 1;
    // SECID 는 쌓인 묶음까지(조립기와 같은 가르기 — 3차 3판 L-10 · 첫 카드만 세면 쌓인 이웃의 SECID 를 다시 냈다)
    long long nextSec  = (long long)std::max({cc_scanMaxId(scanLines, "*SECTION"), KooRemapper::ModelAssembler::sectionIdTop(scanLines), 0}) + 1;
    // MID 는 공용 재질 훑기로 센다(열 재질 TMID · `*MAT_ADD_*` 는 빼고 · 쌓인 재질 묶음은 센다 — 11-08 (d))
    long long nextMid  = (long long)KooRemapper::matids::maxId(scanLines) + 1;
    long long nextSet  = (long long)std::max(cc_scanMaxId(scanLines, "*SET"), 0) + 1;
    // extra part-like ids (CNRB shares the part id space with *PART variants)
    long long nextPidX = std::max(cc_scanMaxPartId(scanLines),
                            cc_scanMaxId(scanLines, "*CONSTRAINED_NODAL_RIGID_BODY"));
    for (const auto& [pid, p] : mesh.getParts()) nextPidX = std::max(nextPidX, (long long)pid);
    ++nextPidX;

    // ★대상은 솔리드 파트뿐이다(2026-12-04) — 셸(COMPOSITE 포함) · 두께 셸 요소가 든 대상은 까닭을 대고 멈춘다. 예전엔 COMPOSITE 셸 대상이
    //   글 없이 rc 1, 두께 셸 대상은 「unsupported *ELEMENT_SOLID layout」 이었다
    for (const auto& [pid, rulePtr] : targets) {
        (void)rulePtr;
        size_t shells = 0, tshells = 0;
        for (const auto& [eid, el] : mesh.getElements()) {
            if (el.partId != pid) continue;
            if (el.type == KooRemapper::ElementType::QUAD4) ++shells;
            else if (mesh.thickShellIds.count(eid)) ++tshells;
        }
        if (shells || tshells) {
            console.error("[cclip] pid " + std::to_string(pid) + " 은 솔리드 파트가 아니다 — 셸 " + std::to_string(shells) + " 개 · 두께 셸 " +
                          std::to_string(tshells) + " 개(COMPOSITE 포함) — cclip 은 솔리드 클립 파트만 바꾼다");
            return 1;
        }
    }
    // ★대상 요소의 절점이 주 덱에 없으면(인클루드 안 · 정의 안 됨) 클립 자리를 셈할 수 없다 — 까닭 글로 rc 1(2026-12-19 · 12차 RD 검토 D8 ·
    //   예전엔 「Parsed: 0 nodes」 뒤 글 없이 rc 1)
    for (const auto& [pid, rulePtr] : targets) {
        (void)rulePtr;
        std::set<int> missing, present;
        for (const auto& [eid, el] : mesh.getElements()) {
            (void)eid;
            if (el.partId != pid) continue;
            mesh.forEachElementNode(el, [&](int nid) { if (nid > 0) (mesh.getNode(nid) ? present : missing).insert(nid); });
        }
        if (missing.empty()) {   // ★주 덱과 인클루드에 겹친 번호(검토 결정 Q4 (가) — assemble 의 B4 글과 같다). 예전엔 주 덱 자리로 클립을 셈했다
            const std::string why = KooRemapper::include_closure::mainOnlyNodesRefusal("cclip", modelPath, present, {}, std::string());
            if (!why.empty()) { console.error(why); return 1; }
            continue;
        }
        const auto hit = KooRemapper::include_closure::nodesInIncludes(modelPath, std::vector<int>(missing.begin(), missing.end()));
        console.error("[cclip] pid " + std::to_string(pid) + " 의 요소가 가리키는 절점 " + std::to_string(missing.size()) + " 개가 주 덱에 없다(첫째 절점 " +
                      std::to_string(hit.n ? hit.first : *missing.begin()) +
                      (hit.n ? " — 인클루드 「" + hit.file + "」 안" : std::string(" — 정의되지 않았다")) +
                      ") — 주 덱 절점 자리로 클립 꼴을 셈하므로 그 파트를 바꿀 수 없다. `flatten_includes: true` 를 주면 닫힘을 펼쳐 한 덱으로 고친다");
        return 1;
    }

    std::vector<CcBuilt> builds;

    for (const auto& [pid, rulePtr] : targets) {
        const CcRule& r = *rulePtr;
        CcBuilt b;
        b.pid = pid;
        b.partTitle = mesh.getParts().at(pid).name;

        // ---- frame
        std::string axisSel = !r.axis.empty() ? r.axis : cfg.axis;
        std::string openSel = !r.open.empty() ? r.open : cfg.open;
        CcFrame fr = deriveBoxFrame(mesh, pid, axisSel, openSel, console);
        if (!fr.valid) return 1;
        b.hInst = fr.hInst;
        b.axisChar = "xyz"[fr.iw];
        b.pressSign = (fr.sw > 0) ? '+' : '-';
        b.openSign = (fr.su > 0) ? '+' : '-';

        // ---- free height / working deflection
        double Hfree = r.freeHeight;
        const CcCalib& cal = r.calib.set ? r.calib : cfg.calib;
        if (!cal.set) { console.error("[cclip] pid " + std::to_string(pid) + ": calibration missing"); return 1; }
        double deltaOp;
        if (cal.hasPoint) deltaOp = cal.pointDefl;
        else if (!cal.curve.empty()) {
            if (!cal.hasOperatingDefl) { console.error("[cclip] curve calibration requires operating_deflection"); return 1; }
            deltaOp = cal.operatingDefl;
        } else { console.error("[cclip] calibration needs point or curve"); return 1; }
        if (Hfree <= 0) Hfree = fr.hInst + ((r.overtravel > 0) ? r.overtravel : deltaOp);
        if (Hfree <= fr.hInst + 1e-9) {
            console.error("[cclip] pid " + std::to_string(pid) + ": free_height (" + std::to_string(Hfree) +
                          ") must exceed installed height (" + std::to_string(fr.hInst) + ")");
            return 1;
        }
        double deltaWork = Hfree - fr.hInst;
        if (std::fabs(deltaWork - deltaOp) > 1e-9)
            console.warning("[cclip] pid " + std::to_string(pid) + ": working deflection from geometry (" +
                            std::to_string(deltaWork) + ") != calibration deflection (" +
                            std::to_string(deltaOp) + ") — using geometry value for pressing, calibration value for stiffness");
        b.freeHeight = Hfree; b.deltaWork = deltaWork;

        // ---- material (rule > global > K-file part material)
        CcMaterial mat = r.material.set ? r.material : cfg.material;
        if (!r.material.set && !cfg.material.set) {
            const MaterialData* md = mesh.getMaterial(mesh.getParts().at(pid).materialId);
            if (md && md->isValid()) { mat.E = md->E; mat.nu = md->nu; if (md->density>0) mat.rho = md->density; if (md->sigy>0) mat.sigy = md->sigy; }
            else console.warning("[cclip] pid " + std::to_string(pid) + ": no usable K-file material — using BeCu defaults");
        }
        b.sigy = mat.sigy;

        // ---- target stiffness + working force
        double kTarget, Fwork;
        if (cal.hasPoint) {
            if (cal.pointDefl <= 0 || cal.pointForce <= 0) { console.error("[cclip] point needs positive deflection/force"); return 1; }
            kTarget = cal.pointForce / cal.pointDefl;
            Fwork = cal.pointForce;
        } else {
            // secant at operating point (guarantees working force); LSQ slope reported as diagnostic
            auto cv = cal.curve;
            std::sort(cv.begin(), cv.end());
            for (const auto& pt : cv)
                if (pt.first <= 0 || pt.second <= 0) {
                    console.error("[cclip] curve points must be positive (deflection, force) — got (" +
                                  std::to_string(pt.first) + ", " + std::to_string(pt.second) +
                                  "); record compression magnitudes, not signed values");
                    return 1;
                }
            if (deltaOp <= 0) { console.error("[cclip] operating_deflection must be positive"); return 1; }
            if (deltaOp > cv.back().first * (1.0 + 1e-9))
                console.warning("[cclip] operating_deflection " + std::to_string(deltaOp) +
                                " exceeds curve range (max " + std::to_string(cv.back().first) +
                                ") — force saturated at the last point (stiffness likely underestimated)");
            double Fop = 0;
            if (deltaOp <= cv.front().first) Fop = cv.front().second * (deltaOp / cv.front().first);
            else if (deltaOp >= cv.back().first) Fop = cv.back().second;
            else for (size_t i = 0; i + 1 < cv.size(); ++i)
                if (deltaOp >= cv[i].first && deltaOp <= cv[i+1].first) {
                    double a = (deltaOp - cv[i].first) / (cv[i+1].first - cv[i].first);
                    Fop = cv[i].second + a * (cv[i+1].second - cv[i].second);
                    break;
                }
            if (!(Fop > 0)) { console.error("[cclip] interpolated working force must be positive"); return 1; }
            kTarget = Fop / deltaOp;
            Fwork = Fop;
            double sdF = 0, sdd = 0;
            for (auto& p : cv) { sdF += p.first * p.second; sdd += p.first * p.first; }
            b.lsqSlope = (sdd > 0) ? sdF / sdd : 0;
            for (auto& p : cv) {
                double resid = std::fabs(p.second - kTarget * p.first) / std::max(1e-12, p.second);
                b.curveMaxResid = std::max(b.curveMaxResid, resid);
            }
            b.usedCurve = true;
        }
        b.kTarget = kTarget; b.Fwork = Fwork;

        // ---- profile + calibration
        if (r.nArc < 2 || r.nFlat < 1 || r.nWidth < 1) {
            console.error("[cclip] pid " + std::to_string(pid) +
                          ": invalid discretization (need n_arc>=2, n_flat>=1, n_width>=1)");
            return 1;
        }
        double W = (r.width > 0) ? r.width : fr.W;
        // tip rise > working deflection keeps the pressed shoulder clear of the mating plane
        double rise = (r.profile.tipRise > 0) ? r.profile.tipRise
                                              : std::min(0.45 * Hfree, 1.2 * deltaWork);
        if (rise < 1.05 * deltaWork)
            console.warning("[cclip] pid " + std::to_string(pid) + ": tip_rise (" + std::to_string(rise) +
                            ") < 1.05x working deflection (" + std::to_string(deltaWork) +
                            ") — pressed shoulder may sit near the mating plane");
        CcProfile prof;
        std::string perr;
        if (!buildCProfile(fr.L, Hfree, rise, r.profile, r.nArc, r.nFlat, prof, perr)) {
            console.error("[cclip] pid " + std::to_string(pid) + ": profile: " + perr); return 1;
        }
        double J = cc_momentIntegralJ(prof);
        if (J <= 0) { console.error("[cclip] pid " + std::to_string(pid) + ": zero moment integral"); return 1; }
        b.J = J;
        b.stripWidth = W;

        double t, E = mat.E;
        if (cal.calibrate == "modulus") {
            if (r.thickness <= 0) { console.error("[cclip] calibrate=modulus requires explicit thickness"); return 1; }
            t = r.thickness;
            E = 12.0 * J * kTarget / (W * t * t * t);
            b.kAchieved = kTarget; b.relErr = 0.0;
        } else {
            t = std::cbrt(12.0 * J * kTarget / (E * W));
            double tc = std::min(std::max(t, cal.tMin), cal.tMax);
            if (tc != t) console.warning("[cclip] pid " + std::to_string(pid) + ": thickness clamped " +
                                          std::to_string(t) + " → " + std::to_string(tc));
            t = tc;
            b.kAchieved = E * W * t * t * t / (12.0 * J);
            b.relErr = std::fabs(b.kAchieved - kTarget) / kTarget;
            if (b.relErr > cal.tolerance) {
                console.error("[cclip] pid " + std::to_string(pid) + ": stiffness error " +
                              std::to_string(b.relErr * 100) + "% exceeds tolerance " +
                              std::to_string(cal.tolerance * 100) + "% (clamped thickness?)");
                return 1;
            }
        }
        b.t = t; b.E = E;

        // solid extrudes ±t/2 along the profile normal; if a bend radius is tighter than
        // t/2 the inner offset surface folds through the curvature centre → inverted
        // (negative-Jacobian) hexes. Guard now that both t and the bend radius are known.
        if (cfg.element == "solid" && prof.r < 0.5 * t) {
            console.error("[cclip] pid " + std::to_string(pid) + ": solid bend radius (" +
                          std::to_string(prof.r) + ") < t/2 (" + std::to_string(0.5*t) +
                          ") — through-thickness self-intersection. Increase profile.radius, or "
                          "reduce thickness/n_thick, or use element: shell");
            return 1;
        }

        // ---- pressed shape (analytic) — moment-matched morph
        double I = W * t * t * t / 12.0;
        double EI = E * I;
        bool pressed = (cfg.mode == "analytic");
        std::vector<CcPt> shape;
        double cScale = 0;
        if (pressed) {
            // shape scale c absorbs large-rotation geometry; the STRESS field is scaled
            // by the calibrated working force so its moment field equilibrates F_work
            // (the measured contact force) at the tip — squeeze_interference principle.
            cScale = cc_solvePressScale(prof, EI, Fwork, fr.hInst, console);
            shape = cc_deformProfile(prof, cScale, EI, nullptr);
            if (std::fabs(cScale) > 1e-12) {
                double geomDev = std::fabs(std::fabs(cScale) - Fwork) / Fwork;
                if (geomDev > 0.30)
                    console.warning("[cclip] pid " + std::to_string(pid) +
                                    ": large-deflection shape factor deviates " +
                                    std::to_string(geomDev * 100) + "% from linear estimate");
            }
        } else {
            shape = prof.pts;
        }

        // ---- strip mesh (shell QUAD4 or through-thickness solid HEX8)
        bool solid = (cfg.element == "solid");
        int nP = (int)shape.size();
        int nW = std::max(1, r.nWidth);
        int nT = solid ? std::max(1, r.nThick) : 0;   // thickness element layers
        int baseNid = (int)nextNid, baseEid = (int)nextEid;   // 상한을 넘었으면 아래에서 쓰지 않는다
        double y0 = (fr.W - W) / 2.0;
        b.isSolid = solid;

        // node id at (profile i, width j, thickness kk)
        auto nid = [&](int i, int j, int kk) {
            return solid ? baseNid + (i*(nW+1)+j)*(nT+1) + kk
                         : baseNid + i*(nW+1) + j;
        };
        // write the node grid for a given profile; solid extrudes ±t/2 along the
        // profile normal n=(-sinθ, cosθ) in the local (x,z) plane
        auto writeNodeGrid = [&](std::ostream& out, const std::vector<CcPt>& pts) {
            out << "*NODE\n";
            for (int i = 0; i < nP; ++i) {
                double nx = -std::sin(pts[i].theta), nz = std::cos(pts[i].theta);
                for (int j = 0; j <= nW; ++j) {
                    double y = y0 + W * j / nW;
                    if (!solid) {
                        double g[3]; cc_toGlobal(fr, pts[i].x, y, pts[i].z, g);
                        bat::writeNode(out, nid(i,j,0), g[0], g[1], g[2], ccFw);
                    } else for (int kk = 0; kk <= nT; ++kk) {
                        double off = ((double)kk/nT - 0.5) * t;
                        double g[3];
                        cc_toGlobal(fr, pts[i].x + off*nx, y, pts[i].z + off*nz, g);
                        bat::writeNode(out, nid(i,j,kk), g[0], g[1], g[2], ccFw);
                    }
                }
            }
        };

        std::ostringstream nodeSS, elSS;
        bat::writeComment(nodeSS, "cclip pid " + std::to_string(pid) + " nodes");
        writeNodeGrid(nodeSS, shape);

        bat::writeComment(elSS, "cclip pid " + std::to_string(pid) + (solid ? " solids" : " shells"));
        if (!solid) {
            elSS << "*ELEMENT_SHELL\n";
            for (int i = 0; i < nP - 1; ++i)
                for (int j = 0; j < nW; ++j)
                    bat::writeShell(elSS, baseEid + i*nW + j, pid,
                                    nid(i,j,0), nid(i+1,j,0), nid(i+1,j+1,0), nid(i,j+1,0), ccFw);
            b.nElems = (nP - 1) * nW;
        } else {
            // pick winding so hex volume is positive (frame handedness varies with signs)
            auto co = [&](int i,int j,int kk,double g[3]){
                double nx=-std::sin(shape[i].theta), nz=std::cos(shape[i].theta);
                double off=((double)kk/nT-0.5)*t;
                cc_toGlobal(fr, shape[i].x+off*nx, y0+W*j/nW, shape[i].z+off*nz, g);
            };
            double A[3],C[3],D[3],Ee[3]; co(0,0,0,A); co(1,0,0,C); co(0,1,0,D); co(0,0,1,Ee);
            double vv[3]={C[0]-A[0],C[1]-A[1],C[2]-A[2]};
            double ww[3]={D[0]-A[0],D[1]-A[1],D[2]-A[2]};
            double uu[3]={Ee[0]-A[0],Ee[1]-A[1],Ee[2]-A[2]};
            double cr[3]={ww[1]*uu[2]-ww[2]*uu[1], ww[2]*uu[0]-ww[0]*uu[2], ww[0]*uu[1]-ww[1]*uu[0]};
            bool flip = (vv[0]*cr[0]+vv[1]*cr[1]+vv[2]*cr[2]) < 0;
            elSS << "*ELEMENT_SOLID\n";
            for (int i = 0; i < nP - 1; ++i)
                for (int j = 0; j < nW; ++j)
                    for (int kk = 0; kk < nT; ++kk) {
                        int b1=nid(i,j,kk),   b2=nid(i+1,j,kk),   b3=nid(i+1,j+1,kk),   b4=nid(i,j+1,kk);
                        int t1=nid(i,j,kk+1), t2=nid(i+1,j,kk+1), t3=nid(i+1,j+1,kk+1), t4=nid(i,j+1,kk+1);
                        int eid = baseEid + (i*nW + j)*nT + kk;
                        if (!flip) bat::writeSolid(elSS, eid, pid, b1,b2,b3,b4, t1,t2,t3,t4, ccFw);
                        else       bat::writeSolid(elSS, eid, pid, t1,t2,t3,t4, b1,b2,b3,b4, ccFw);
                    }
            b.nElems = (nP - 1) * nW * nT;
        }
        b.nNodes = nP * (nW + 1) * (solid ? (nT + 1) : 1);
        nextNid += b.nNodes;
        nextEid += b.nElems;
        b.nodeCards = nodeSS.str();
        b.shellCards = elSS.str();

        // free-state node cards (as-designed companion; same ids/connectivity)
        if (cfg.freeOutput && pressed) {
            std::ostringstream fSS;
            bat::writeComment(fSS, "cclip pid " + std::to_string(pid) + " nodes (free/as-designed)");
            writeNodeGrid(fSS, prof.pts);
            b.freeNodeCards = fSS.str();
        }

        // ---- section + material cards (new SECID/MID, PID kept)
        b.newSecid = (int)nextSec++;
        b.newMid = (int)nextMid++;
        double rhoClip = mat.rho;
        const MaterialData* mdBox = mesh.getMaterial(mesh.getParts().at(pid).materialId);
        double rhoBox = (mdBox && mdBox->density > 0) ? mdBox->density : mat.rho;
        b.massBox = rhoBox * fr.L * fr.W * fr.hInst;
        double stripArea = prof.pts.back().s * W;
        b.massClip = rhoClip * stripArea * t;
        if (r.matchMass && b.massClip > 0) {
            rhoClip *= b.massBox / b.massClip;
            b.massClip = b.massBox;
        }
        std::ostringstream secSS, matSS;
        if (!solid) {
            bat::writeSectionShell(secSS, b.newSecid, r.elform, t);
        } else {
            // ELFORM -2 (fully integrated, assumed strain) bends thin solids without
            // hourglass control or shear locking; user elform overrides the default
            int elfS = (r.elform == 16) ? -2 : r.elform;
            bat::writeSectionSolid(secSS, b.newSecid, elfS);
        }
        cc_writeMatElastic(matSS, b.newMid, rhoClip, E, mat.nu, "CCLIP_" + std::to_string(pid));
        b.sectionCard = secSS.str();
        b.matCard = matSS.str();

        // ---- initial stress (pressed bending state, tangent-aligned uniaxial)
        if (pressed) {
            double stressSign = (cScale >= 0) ? 1.0 : -1.0;
            for (int i = 0; i < nP - 1; ++i) {
                double dKm = stressSign * Fwork * 0.5 * (cc_unitMoment(prof, i) + cc_unitMoment(prof, i+1)) / EI;
                double sigSurf = E * dKm * t / 2.0;   // peak fiber stress at the surface
                b.sigMax = std::max(b.sigMax, std::fabs(sigSurf));
                double thm = 0.5 * (shape[i].theta + shape[i+1].theta);
                double tau[3] = {0,0,0};
                tau[fr.iu] = std::cos(thm) * fr.su;
                tau[fr.iw] = std::sin(thm) * fr.sw;
                double comp[6] = { tau[0]*tau[0], tau[1]*tau[1], tau[2]*tau[2],
                                   tau[0]*tau[1], tau[1]*tau[2], tau[2]*tau[0] };
                if (!solid) {
                    // sigma(zeta)=-E*dK*zeta → top(T=+1,+normal)=-sigSurf, bottom=+sigSurf
                    CcStressRow row;
                    for (int k = 0; k < 6; ++k) { row.top[k] = -sigSurf * comp[k]; row.bot[k] = +sigSurf * comp[k]; }
                    for (int j = 0; j < nW; ++j)
                        b.stress.push_back({ baseEid + i * nW + j, row });
                } else {
                    // each thickness layer holds its element-center fiber stress
                    for (int kk = 0; kk < nT; ++kk) {
                        double zeta = (((double)kk + 0.5)/nT - 0.5) * t;   // +t/2 = +normal (top)
                        double sig = -E * dKm * zeta;
                        std::array<double,6> s;
                        for (int k = 0; k < 6; ++k) s[k] = sig * comp[k];
                        for (int j = 0; j < nW; ++j)
                            b.stressSolid.push_back({ baseEid + (i*nW + j)*nT + kk, s });
                    }
                }
            }
            if (mat.sigy > 0 && b.sigMax > 0.8 * mat.sigy)
                console.warning("[cclip] pid " + std::to_string(pid) + ": sig_max " + std::to_string(b.sigMax) +
                                " MPa exceeds 0.8*sigy (" + std::to_string(0.8*mat.sigy) +
                                ") — plasticity expected, v1 is elastic-only");
        }

        // ---- attach (cnrb): foot nodes + nearby non-target-part nodes within attach_tol
        if (cfg.attach == "cnrb") {
            std::vector<int> setNids;
            for (int i = 0; i <= prof.iFootEnd; ++i)
                for (int j = 0; j <= nW; ++j) {
                    if (!solid) setNids.push_back(nid(i,j,0));
                    else for (int kk = 0; kk <= nT; ++kk) setNids.push_back(nid(i,j,kk));
                }
            // foot bbox in global coords
            double g0[3], g1[3];
            cc_toGlobal(fr, 0.0, y0, 0.0, g0);
            cc_toGlobal(fr, prof.Lb, y0 + W, 0.0, g1);
            double flo[3], fhi[3];
            for (int a = 0; a < 3; ++a) { flo[a] = std::min(g0[a], g1[a]) - cfg.attachTol; fhi[a] = std::max(g0[a], g1[a]) + cfg.attachTol; }
            std::set<int> targetNids;
            for (const auto& [eid, elem] : mesh.getElements())
                if (elem.partId == pid) for (int i2 = 0; i2 < 8; ++i2) targetNids.insert(elem.nodeIds[i2]);
            int boardHits = 0;
            for (const auto& [nid, node] : mesh.getNodes()) {
                if (targetNids.count(nid)) continue;
                double p[3] = { node.position.x, node.position.y, node.position.z };
                if (p[0] >= flo[0] && p[0] <= fhi[0] && p[1] >= flo[1] && p[1] <= fhi[1] &&
                    p[2] >= flo[2] && p[2] <= fhi[2]) { setNids.push_back(nid); ++boardHits; }
            }
            if (boardHits == 0)
                console.warning("[cclip] pid " + std::to_string(pid) +
                                ": attach=cnrb found no board nodes within attach_tol — CNRB spans foot only");
            std::ostringstream atSS;
            int sid = (int)nextSet++;
            bat::writeSetNodeList(atSS, sid, "CCLIP_FOOT_" + std::to_string(pid), setNids);
            int cnrbPid = (int)nextPidX++;
            atSS << "*CONSTRAINED_NODAL_RIGID_BODY\n"
                 << "$#     pid     cid    nsid   pnode    iprt  drflag  rrflag\n";
            char buf[128];
            snprintf(buf, sizeof(buf), "%10d%10d%10d\n", cnrbPid, 0, sid);
            atSS << buf;
            b.attachCards = atSS.str();
        }

        // ---- deck mode: standalone compression deck per clip
        if (cfg.mode == "deck") {
            if (solid)
                console.info("[cclip] pid " + std::to_string(pid) +
                             ": deck uses a shell idealization of the clip (F-δ validation); "
                             "the main output is the solid clip");
            std::string deckPath = outPrefixPath + "_cclip_deck_" + std::to_string(pid) + ".k";
            std::ofstream dk(deckPath);
            if (!dk.is_open()) { console.error("[cclip] cannot write deck: " + deckPath); return 1; }
            dk << "*KEYWORD\n*TITLE\ncclip compression deck pid " << pid << "\n";
            // free-state strip (local pid 1) + rigid plate (pid 2)
            dk << "*NODE\n";
            int dn = 1;
            std::map<int,int> localNid;   // strip grid (i,j) → local id
            for (int i = 0; i < nP; ++i)
                for (int j = 0; j <= nW; ++j) {
                    double g[3];
                    cc_toGlobal(fr, prof.pts[i].x, y0 + W * j / nW, prof.pts[i].z, g);
                    bat::writeNode(dk, dn, g[0], g[1], g[2]);
                    localNid[i * (nW+1) + j] = dn++;
                }
            // plate: 4 nodes just above the contact arm. Midplane standoff covers both
            // shell contact thicknesses (clip t/2 + plate t/2) plus a small clearance,
            // so contact initializes penetration-free; the ram travel adds the same
            // clearance so the tip still compresses by exactly deltaWork.
            const double plateT = 0.5, clearance = 0.01;
            double gap = clearance + t / 2.0 + plateT / 2.0;
            double zPlate = Hfree + gap;
            double xA = prof.Lb - prof.Lt, xB = prof.Lb;
            int pn[4];
            for (int k = 0; k < 4; ++k) {
                double px = (k==0||k==3) ? xA - 0.2 : xB + 0.2;
                double py = (k<2) ? y0 - 0.2 : y0 + W + 0.2;
                double g[3];
                cc_toGlobal(fr, px, py, zPlate, g);
                bat::writeNode(dk, dn, g[0], g[1], g[2]);
                pn[k] = dn++;
            }
            dk << "*ELEMENT_SHELL\n";
            int de = 1;
            for (int i = 0; i < nP - 1; ++i)
                for (int j = 0; j < nW; ++j)
                    bat::writeShell(dk, de++, 1,
                                    localNid[i*(nW+1)+j], localNid[(i+1)*(nW+1)+j],
                                    localNid[(i+1)*(nW+1)+j+1], localNid[i*(nW+1)+j+1]);
            bat::writeShell(dk, de++, 2, pn[0], pn[1], pn[2], pn[3]);
            bat::writePart(dk, "CCLIP", 1, 1, 1);
            bat::writeSectionShell(dk, 1, r.elform, t);
            cc_writeMatElastic(dk, 1, rhoClip, E, mat.nu, "CCLIP");
            bat::writePart(dk, "PRESS_PLATE", 2, 2, 2);
            bat::writeSectionShell(dk, 2, 2, plateT);
            // plate free only along compression axis: CON1 code by axis (x→5, y→6, z→4), all rotations fixed
            int con1 = (fr.iw == 0) ? 5 : (fr.iw == 1) ? 6 : 4;
            cc_writeMatRigid(dk, 2, 7.85e-9, 210000.0, 0.3, 1, con1, 7, "PRESS_PLATE");
            // foot SPC
            std::vector<int> footN;
            for (int i = 0; i <= prof.iFootEnd; ++i)
                for (int j = 0; j <= nW; ++j) footN.push_back(localNid[i*(nW+1)+j]);
            bat::writeSetNodeList(dk, 1, "CCLIP_FOOT", footN);
            cc_writeSpcSet(dk, 1);
            // tip node set (upper contact arm) for contact
            std::vector<int> tipN;
            for (int i = prof.iFootEnd; i < nP; ++i)
                if (prof.pts[i].z >= Hfree - 0.5 * rise)
                    for (int j = 0; j <= nW; ++j) tipN.push_back(localNid[i*(nW+1)+j]);
            bat::writeSetNodeList(dk, 2, "CCLIP_TIP", tipN);
            cc_writeContactNodesToSurface(dk, 2, 2);
            // prescribed compression: ram closes the surface clearance then compresses the
            // tip by exactly deltaWork (contact thicknesses handled by LS-DYNA, SST/MST=0);
            // global displacement sign follows the frame's sw
            bat::writeDefineCurve(dk, 1, "cclip_compress", {{0.0, 0.0}, {1.0, -fr.sw * (deltaWork + clearance)}});
            cc_writeBpmRigid(dk, 2, fr.iw + 1, 1);
            // implicit quasi-static (card text mirrors implicit op level defaults)
            dk << "*CONTROL_IMPLICIT_GENERAL\n$#  imflag       dt0\n         1       0.1\n";
            dk << "*CONTROL_IMPLICIT_SOLUTION\n$#  nsolvr    ilimit    maxref     dctol     ectol\n"
                  "        12        11        15     0.001      0.01\n";
            dk << "*CONTROL_IMPLICIT_AUTO\n$#   iauto    iteopt    itewin     dtmin     dtmax\n"
                  "         1        11         5       0.0       0.0\n";
            dk << "*CONTROL_TERMINATION\n$#  endtim\n       1.0\n";
            dk << "*DATABASE_RCFORC\n      0.01         0\n";
            dk << "*DATABASE_NODOUT\n      0.01         0\n";
            bat::writeSetPartList(dk, 3, "CCLIP_PART", {1});
            dk << "*INTERFACE_SPRINGBACK_LSDYNA\n$#    psid\n         3\n";
            dk << "*END\n";
            if (std::string why; !KooRemapper::deck_write::finish(dk, deckPath, &why)) {   // 디스크가 차면 잘린 파일을 rc 0 으로 냈다(L-18)
                console.error("[cclip] 압축 덱 쓰기가 멈췄다: " + why);
                return 1;
            }
            b.deckFile = deckPath;
            console.info("[cclip] pid " + std::to_string(pid) + ": compression deck → " + deckPath);
        }

        // orphan nodes: target-part nodes not used by any other part's elements
        {
            std::set<int> targetNids, otherNids;
            for (const auto& [eid, elem] : mesh.getElements()) {
                auto& dst = (elem.partId == pid) ? targetNids : otherNids;
                for (int i2 = 0; i2 < 8; ++i2) dst.insert(elem.nodeIds[i2]);
            }
            for (int nid : targetNids) if (!otherNids.count(nid)) ++b.orphanNodes;
        }

        // console report
        {
            std::ostringstream os;
            os << std::fixed << std::setprecision(4);
            os << "[cclip] pid " << pid << " (" << b.partTitle << "): " << (solid ? "solid" : "shell")
               << " L=" << fr.L << " W=" << W
               << " h_inst=" << fr.hInst << " H_free=" << Hfree << " δ=" << deltaWork
               << " press_from=" << b.pressSign << b.axisChar << " open=" << b.openSign;
            console.info(os.str());
            std::ostringstream os2;
            os2 << std::scientific << std::setprecision(4);
            os2 << "[cclip]   k_target=" << kTarget << " N/mm → t=" << b.t << " mm"
                << " (k_achieved=" << b.kAchieved << ", err=" << std::fixed << std::setprecision(2)
                << b.relErr * 100 << "%), F_work=" << std::setprecision(3) << b.Fwork << " N";
            console.info(os2.str());
            if (b.usedCurve) {
                std::ostringstream os3;
                os3 << "[cclip]   curve: secant@δ_op used; LSQ slope=" << std::scientific << std::setprecision(4)
                    << b.lsqSlope << ", max residual=" << std::fixed << std::setprecision(1)
                    << b.curveMaxResid * 100 << "% — v1 matches LINEAR (secant) stiffness only";
                console.info(os3.str());
            }
            if (pressed) {
                std::ostringstream os4;
                os4 << "[cclip]   sig_max=" << std::fixed << std::setprecision(1) << b.sigMax
                    << " MPa" << (b.sigy > 0 ? (" (sigy=" + std::to_string((int)b.sigy) + ")") : "");
                console.info(os4.str());
            }
        }

        builds.push_back(std::move(b));
    }

    // ------------------------------------------------------------------
    // Splice model: remove target solids, retarget parts, insert new cards
    // ------------------------------------------------------------------
    std::set<int> pidSet;
    for (const auto& b : builds) pidSet.insert(b.pid);
    int expectedElems = 0;
    for (const auto& [eid, elem] : mesh.getElements())
        if (pidSet.count(elem.partId)) ++expectedElems;
    int removedElems = cc_removeSolidElements(lines, pidSet);
    if (removedElems != expectedElems) {
        console.error("[cclip] element removal mismatch: parsed mesh has " +
                      std::to_string(expectedElems) + " target element(s) but splice removed " +
                      std::to_string(removedElems) + " — unsupported *ELEMENT_SOLID layout; aborting to avoid a corrupt deck");
        return 1;
    }
    console.info("[cclip] Removed " + std::to_string(removedElems) + " solid element(s)");

    for (const auto& b : builds) {
        CcPartLine pl = cc_findPartLine(lines, b.pid);
        if (pl.lineIdx < 0) { console.error("[cclip] *PART line for pid " + std::to_string(b.pid) + " not found"); return 1; }
        lines[pl.lineIdx] = cc_updatePartLine(lines[pl.lineIdx], b.newSecid, b.newMid);
        if (pl.secid > 0 && !cc_idShared(lines, 1, pl.secid, b.pid)) {
            // 그 SECID 의 **묶음만** 지운다(3차 3판 L-10 — 예전엔 첫 묶음이 같으면 블록을 통째로 지워 쌓인 다른 파트의 섹션을 잃었다)
            int kept = 0;
            KooRemapper::ModelAssembler::removeSectionSets(lines, pl.secid, kept);
            if (kept > 0)
                console.warning("[cclip] *SECTION SECID=" + std::to_string(pl.secid) + " 은 줄 수를 모르는 묶음이라 지우지 않았다(쌓인 이웃을 잃지 않게)");
        }
        if (pl.mid > 0 && !cc_idShared(lines, 2, pl.mid, b.pid)) {
            // 그 MID 의 **구조 재질 정의만** 지운다(11-08 (b)) — 같은 번호 TMID 의 열 재질 · PID 꼴 덧붙임(`*MAT_ADD_THERMAL_EXPANSION` 등 —
            // 파트는 남는다) · 같은 블록에 쌓인 다른 재질은 둔다. 예전엔 첫 칸이 그 MID 인 `*MAT` 블록을 다 지웠다. 재질이 덱에서 사라지면
            // 그 MID 에 덧붙인 카드(EROSION · GISSMO … — 첫 칸이 MID)도 지운다 — 남기면 없는 재질을 가리킨다
            KooRemapper::matids::removeDefinition(lines, pl.mid);
            bool inIncl = false;
            for (const auto& f : inclClosure.files)
                if (KooRemapper::matids::defined(f.lines).count(pl.mid)) inIncl = true;
            if (!KooRemapper::matids::defined(lines).count(pl.mid) && !inIncl) KooRemapper::matids::removeMidAddOns(lines, pl.mid);
        }
    }

    std::ostringstream ins;
    for (const auto& b : builds) {
        ins << b.nodeCards << b.shellCards << b.sectionCard << b.matCard << b.attachCards;
    }
    bool anyStress = false;
    for (const auto& b : builds) if (!b.stress.empty() || !b.stressSolid.empty()) anyStress = true;
    // *INCLUDE must be relative to the DECK's directory (LS-DYNA convention),
    // so use the basename even when output points into a subdirectory
    // ★정수 상한 — 새 절점 · 요소 · 섹션 · 재질 · 세트 · 파트 번호의 끝이 2147483647 을 넘으면 아무 산출도 쓰지 않는다
    {
        const std::pair<const char*, long long> last[] = {{"절점 번호", nextNid - 1}, {"요소 번호", nextEid - 1},
                                                          {"섹션 번호", nextSec - 1}, {"재질 번호", nextMid - 1},
                                                          {"세트 번호", nextSet - 1}, {"파트 번호", nextPidX - 1}};
        for (const auto& [what, v] : last) {
            if (v <= std::numeric_limits<int>::max()) continue;
            console.error("[cclip] " + KooRemapper::ids::limitWhy(what, v) + " — 출력 파일을 쓰지 않았습니다");
            return 1;
        }
    }
    std::string dynainName = outPrefix + ".dynain";
    {
        size_t sl = dynainName.find_last_of("/\\");
        if (sl != std::string::npos) dynainName = dynainName.substr(sl + 1);
    }
    if (anyStress) {
        std::vector<std::pair<int,const CcStressRow*>> shRows;
        std::vector<std::pair<int,std::array<double,6>>> soRows;
        for (const auto& b : builds) {
            for (const auto& [eid, sr] : b.stress) shRows.push_back({eid, &sr});
            for (const auto& kv : b.stressSolid) soRows.push_back(kv);
        }
        auto emit = [&](std::ostream& out) {
            if (!shRows.empty()) cc_writeInitialStressShell(out, shRows);
            if (!soRows.empty()) cc_writeInitialStressSolid(out, soRows);
        };
        if (cfg.stressOutput == "embed") {
            emit(ins);
        } else {
            std::string dynainPath = outPrefixPath + ".dynain";
            // 본 덱과 같은 개행을 쓴다 — dynain 은 *INCLUDE 로 함께 풀리므로 갈리면 안 된다.
            KooRemapper::DeckWriter df_w(dynainPath, KooRemapper::deck_newline::detect(modelOrig));
            if (!df_w.ok()) { console.error("[cclip] cannot write: " + dynainPath); return 1; }
            std::ostringstream dfs;   // 표준 폭으로 지어 본 덱이 LONG 이면 LONG=Y 로 넓힌다
            dfs << "*KEYWORD\n";
            emit(dfs);
            dfs << "*END\n";
            df_w.stream() << KooRemapper::widenGeneratedDeck(dfs.str(), ccFw);
            df_w.close();
            ins << "*INCLUDE\n" << dynainName << "\n";
            console.info("[cclip] Initial stress → " + dynainPath);
        }
    }
    // free-state (as-designed) companion — same box replacement, un-pressed clip
    // geometry, NO initial stress. Built from a copy of the shared retargeted lines
    // BEFORE the pressed insert mutates them.
    if (cfg.freeOutput) {
        std::ostringstream insFree;
        bool haveFree = false;
        for (const auto& b : builds) {
            if (b.freeNodeCards.empty()) continue;
            haveFree = true;
            insFree << b.freeNodeCards << b.shellCards << b.sectionCard << b.matCard << b.attachCards;
        }
        if (haveFree) {
            std::vector<std::string> freeLines = lines;
            kw_insertBeforeEnd(freeLines, insFree.str());
            std::string freePath = outPrefixPath + "_free.k";
            KooRemapper::DeckWriter ff_w(freePath, KooRemapper::deck_newline::detect(modelOrig));
            if (!ff_w.ok()) { console.error("[cclip] cannot write: " + freePath); return 1; }
            std::ostream& ff = ff_w.stream();
            for (const auto& l : freeLines) ff << l << "\n";
            ff_w.close();
            console.info("[cclip] Free-state (as-designed) model → " + freePath);
        } else {
            console.info("[cclip] free_output: main output is already the free state (deck mode) — skipped");
        }
    }

    kw_insertBeforeEnd(lines, ins.str());

    KooRemapper::DeckWriter of_w(outPath, KooRemapper::deck_newline::detect(modelOrig));
    if (!of_w.ok()) { console.error("[cclip] cannot write: " + outPath); return 1; }
    std::ostream& of = of_w.stream();
    for (const auto& l : lines) of << l << "\n";
    of_w.close();
    if (const std::string w = KooRemapper::foamref::check("cclip", modelOrig, outPath); !w.empty()) console.warning(w);
    {   // 새 형상 경고(A4) — 이 실행이 낸 클립 절점 수
        const long long made = nextNid - nextNid0;
        const std::string w = KooRemapper::newnoderefs::newGeometryWarning("cclip", made > 0 ? (size_t)made : 0, a4Refs);
        if (!w.empty()) console.println(w);
    }
    console.success("[cclip] Done → " + outPath);

    // ------------------------------------------------------------------
    // JSON report
    // ------------------------------------------------------------------
    if (cfg.report) {
        std::string repPath = outPrefixPath + "_cclip_report.json";
        std::ofstream rf(repPath);
        if (!rf.is_open()) {   // 예전엔 못 열면 조용히 건너뛰어 rc 0 이었다(3차 4판 L-19 — 보고 자리가 폴더)
            console.error("[cclip] 보고를 쓸 수 없다: " + repPath);
            return 1;
        }
        if (rf.is_open()) {
            rf << std::scientific << std::setprecision(6);
            rf << "{\n  \"mode\": \"" << cfg.mode << "\",\n  \"stress_output\": \"" << cfg.stressOutput << "\",\n  \"clips\": [\n";
            for (size_t i = 0; i < builds.size(); ++i) {
                const auto& b = builds[i];
                rf << "    {\n"
                   << "      \"pid\": " << b.pid << ",\n"
                   << "      \"part_title\": \"" << cc_jsonEsc(b.partTitle) << "\",\n"
                   << "      \"installed_height\": " << b.hInst << ",\n"
                   << "      \"free_height\": " << b.freeHeight << ",\n"
                   << "      \"operating_deflection\": " << b.deltaWork << ",\n"
                   << "      \"operating_force\": " << b.Fwork << ",\n"
                   << "      \"target_stiffness\": " << b.kTarget << ",\n"
                   << "      \"achieved_stiffness\": " << b.kAchieved << ",\n"
                   << "      \"rel_error\": " << b.relErr << ",\n"
                   << "      \"thickness\": " << b.t << ",\n"
                   << "      \"E\": " << b.E << ",\n"
                   << "      \"moment_integral_J\": " << b.J << ",\n"
                   << "      \"axis\": \"" << b.axisChar << "\",\n"
                   << "      \"press_from\": \"" << b.pressSign << b.axisChar << "\",\n"
                   << "      \"open\": \"" << b.openSign << "\",\n"
                   << "      \"strip_width\": " << b.stripWidth << ",\n"
                   << "      \"element\": \"" << (b.isSolid ? "solid" : "shell") << "\",\n"
                   << "      \"sig_max\": " << b.sigMax << ",\n"
                   << "      \"sigy\": " << b.sigy << ",\n"
                   << "      \"mass_box\": " << b.massBox << ",\n"
                   << "      \"mass_clip\": " << b.massClip << ",\n"
                   << "      \"orphan_nodes\": " << b.orphanNodes << ",\n"
                   << "      \"nodes\": " << b.nNodes << ",\n"
                   << "      \"elements\": " << b.nElems << ",\n"
                   << "      \"used_curve\": " << (b.usedCurve ? "true" : "false") << ",\n"
                   << "      \"lsq_slope\": " << b.lsqSlope << ",\n"
                   << "      \"curve_max_residual\": " << b.curveMaxResid << ",\n"
                   << "      \"new_secid\": " << b.newSecid << ",\n"
                   << "      \"new_mid\": " << b.newMid
                   << (b.deckFile.empty() ? "" : (std::string(",\n      \"deck_file\": \"") + cc_jsonEsc(b.deckFile) + "\""))
                   << "\n    }" << (i + 1 < builds.size() ? "," : "") << "\n";
            }
            rf << "  ],\n  \"limitations\": \"v1: linear(secant) stiffness match; elastic bending prestress only; shell contact gap ~t/2 not compensated\"\n}\n";
            if (std::string why; !KooRemapper::deck_write::finish(rf, repPath, &why)) {   // 디스크가 차면 잘린 파일을 rc 0 으로 냈다(L-18)
                console.error("[cclip] 보고 쓰기가 멈췄다: " + why);
                return 1;
            }
            console.info("[cclip] Report → " + repPath);
        }
    }
    return 0;
}
