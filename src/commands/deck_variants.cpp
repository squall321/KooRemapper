// deck_variants 부르기 — 설정 · 정의 · 후보 · 기저를 읽고 기준 덱을 한 번 읽어 후보마다 덱을 짓고(값 지문 이름 · 같은 지문은 건너뜀) 보고 JSON 을 쓴다
#include "deck_variants.h"

#include "assembly/ModelAssembler.h"
#include "cli/ConsoleOutput.h"
#include "parser/DeckScan.h"
#include "parser/DeckVariants.h"
#include "parser/FoamReference.h"   // 기준 형상 카드가 산출의 메시와 맞나
#include "parser/IncludeClosure.h"
#include "parser/OutputGuard.h"
#include "util/RelPath.h"
#include "util/Sha256.h"
#include "util/StagedWrite.h"
#include "util/StrictJson.h"
#include "util/Utf8.h"
#include "util/YamlComment.h"
#include "util/YamlLogicalLines.h"

#include <filesystem>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

// 왜 이 op 이 있나 (2026-12-19 · DF-RL4 + DF-RL5).
//
//   포털 계약 v1.7 §7 · §8 · 사용자 결정 12-12 「묻는 것 여덟」 4 — 「일괄 덱은 세션 안 variants/<일괄 열쇠 12>/<값 지문 12>.k(새 종류 variant · 같은 값
//   지문이면 다시 안 지음) … 기저 적용과 덱 변수는 한 C++ op(기준 덱 한 번 읽고 후보 N 개 · 번호 그대로 검사 · 같은 품질 관문 · CLI SIF 에서도 같은 op)」.
//   이름(12-14) — op `deck_variants` · 산출 파일 종류 `variant`. 간격 목표 · 맞대기(12-15 「deck_variants 첫 판에 넣는다」).
//   기저 nonlinearity(12-19) — 「후보마다 보고에 nonlinearity 값을 싣고 거절 · 경고는 하지 않는다(StepForge 와 같음). 문턱을 정할 실측이 아직 없다.」
//
// 산출 — <output>/<일괄 열쇠 12>/<값 지문 12>.k(후보마다 · 임시 파일 → 되읽기 대조 · 품질 관문 → 바꿔 넣기) · 보고 JSON(늘 쓴다 · 거절해도).
// rc — 사전 검사(정의 · 기저 · 덱 대조)가 걸리면 1(덱 없음). 후보 하나라도 거절이면 1(다른 후보의 덱은 남는다 · 보고에 후보마다 상태).

using KooRemapper::ConsoleOutput;

namespace {

namespace fs = std::filesystem;
namespace vr = KooRemapper::variants;

bool readFile(const std::string& path, std::string& out) {
    std::ifstream f(path, std::ios::binary);
    if (!f.is_open()) return false;
    std::ostringstream ss;
    ss << f.rdbuf();
    out = ss.str();
    return true;
}

std::string q(const std::string& s) { return vr::pyJsonQuote(KooRemapper::util::validUtf8(s)); }

std::string trimStr(const std::string& s) { return KooRemapper::yamlTrimEdges(s); }

struct Row {
    std::string id, fingerprint, state = "refused", file, sha256, why, valuesJson = "null", source;
    bool hasId = false;
    long long bytes = 0;
    vr::Outcome oc;
    bool applied = false;    // 적용 · 대조를 거쳤다(지은 덱 — 수치 칸을 싣는다)
    std::map<std::string, double> nonlinearity;
};

struct Report {
    bool ok = false;
    std::string batchKey, deckSha, outputDir;
    std::vector<KooRemapper::carryover::IncludeEntry> includes;
    std::vector<vr::Problem> problems, warnings;
    std::vector<std::string> varLines;   // 변수마다 보고 한 줄(JSON)
    std::vector<Row> rows;
};

std::string reportJson(const Report& r) {
    std::ostringstream o;
    long long built = 0, existing = 0, refused = 0;
    for (const auto& w : r.rows) (w.state == "built" ? built : w.state == "existing" ? existing : refused)++;
    o << "{\n  \"format\": \"dynaforge-deck-variants\",\n  \"version\": 1,\n  \"ok\": " << (r.ok ? "true" : "false") << ",\n";
    o << "  \"batch_key\": " << (r.batchKey.empty() ? "null" : q(r.batchKey)) << ",\n";
    o << "  \"output_dir\": " << (r.outputDir.empty() ? "null" : q(r.outputDir)) << ",\n";
    o << "  \"deck\": {\"sha256\": " << (r.deckSha.empty() ? "null" : q(r.deckSha)) << ", \"includes\": [";
    for (size_t k = 0; k < r.includes.size(); ++k)
        o << (k ? ", " : "") << "{\"relpath\": " << q(r.includes[k].relpath) << ", \"sha256\": " << q(r.includes[k].sha256) << "}";
    o << "]},\n  \"variables\": [";
    for (size_t k = 0; k < r.varLines.size(); ++k) o << (k ? ",\n    " : "\n    ") << r.varLines[k];
    o << (r.varLines.empty() ? "],\n" : "\n  ],\n");
    o << "  \"counts\": {\"built\": " << built << ", \"existing\": " << existing << ", \"refused\": " << refused << "},\n";
    o << "  \"candidates\": [";
    for (size_t k = 0; k < r.rows.size(); ++k) {
        const Row& w = r.rows[k];
        o << (k ? ",\n    " : "\n    ") << "{\"id\": " << (w.hasId ? q(w.id) : "null") << ", \"fingerprint\": " << (w.fingerprint.empty() ? "null" : q(w.fingerprint))
          << ", \"values\": " << w.valuesJson << ", \"state\": " << q(w.state) << ", \"file\": " << (w.file.empty() ? "null" : q(w.file))
          << ", \"sha256\": " << (w.sha256.empty() ? "null" : q(w.sha256)) << ", \"bytes\": " << (w.sha256.empty() ? std::string("null") : std::to_string(w.bytes));
        if (w.applied) {
            o << ", \"nodes_moved\": " << w.oc.nodesMoved << ", \"max_disp\": " << vr::pyFloatRepr(w.oc.maxDisp) << ", \"quality\": {\"checked\": " << w.oc.checked
              << ", \"inverted\": " << w.oc.inverted << ", \"flipped\": " << w.oc.flipped << ", \"min_ratio\": "
              << (w.oc.hasRatio ? vr::pyFloatRepr(w.oc.minRatio) : std::string("null")) << ", \"corner_only\": " << w.oc.cornerOnly
              << ", \"flat\": " << w.oc.flat << "}";
        } else {
            o << ", \"nodes_moved\": null, \"max_disp\": null, \"quality\": null";
        }
        o << ", \"nonlinearity\": ";
        if (w.nonlinearity.empty()) o << "null";
        else {
            o << "{";
            size_t i = 0;
            for (const auto& [n, x] : w.nonlinearity) o << (i++ ? ", " : "") << q(n) << ": " << vr::pyFloatRepr(x);
            o << "}";
        }
        o << ", \"changes\": [";
        for (size_t i = 0; i < w.oc.changes.size(); ++i) o << (i ? ", " : "") << q(w.oc.changes[i]);
        o << "], \"why\": " << (w.why.empty() ? "null" : q(w.why)) << "}";
    }
    o << (r.rows.empty() ? "],\n" : "\n  ],\n");
    auto list = [&](const char* key, const std::vector<vr::Problem>& v, bool last) {
        o << "  \"" << key << "\": [";
        for (size_t k = 0; k < v.size(); ++k) o << (k ? ",\n    " : "\n    ") << "{\"kind\": " << q(v[k].kind) << ", \"detail\": " << q(v[k].detail) << "}";
        o << (v.empty() ? "]" : "\n  ]") << (last ? "\n" : ",\n");
    };
    list("problems", r.problems, false);
    list("warnings", r.warnings, true);
    o << "}\n";
    return o.str();
}

}  // namespace

int runDeckVariants(const std::string& yamlFile, ConsoleOutput& console) {
    const std::string tag = "[deck_variants] ";
    {
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("deck_variants", tabLine));
            return 1;
        }
    }
    KooRemapper::YamlIn f(yamlFile);
    if (!f.is_open()) { console.error(f.error().empty() ? "Cannot open: " + yamlFile : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);
    std::string model, variables, candidates, output, report;
    std::vector<std::string> bases;
    bool flatten = false, basesBlock = false;
    std::vector<std::string> unknown, bad;
    std::set<std::string> seen;
    for (std::string ln; std::getline(f, ln);) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        const std::string tr = trimStr(KooRemapper::yamlStripComment(ln));
        if (tr.empty()) continue;
        if (basesBlock && tr.rfind("- ", 0) == 0 && KooRemapper::yamlCountIndent(ln) > 0) {
            bases.push_back(KooRemapper::yamlDecodeQuotedScalar(trimStr(tr.substr(2))));
            continue;
        }
        basesBlock = false;
        if (KooRemapper::yamlCountIndent(ln) > 0) { bad.push_back("들여 쓴 줄 「" + tr + "」 — 맨 위 키만 받는다"); continue; }
        const size_t cp = tr.find(':');
        if (cp == std::string::npos) { bad.push_back("「" + tr + "」 — 키: 값 꼴이 아니다"); continue; }
        const std::string key = trimStr(tr.substr(0, cp));
        const std::string raw = trimStr(tr.substr(cp + 1));
        const std::string val = KooRemapper::yamlDecodeQuotedScalar(raw);
        if (!seen.insert(key).second) { bad.push_back("키 " + key + " 가 두 번 있다"); continue; }
        if (key == "model") model = val;
        else if (key == "variables") variables = val;
        else if (key == "candidates") candidates = val;
        else if (key == "output") output = val;
        else if (key == "report") report = val;
        else if (key == "flatten_includes") {
            bool ok = true;
            flatten = KooRemapper::yamlBoolValue(val, ok);
            if (!ok) bad.push_back("flatten_includes 값 「" + val + "」 을 참 · 거짓으로 읽지 못했다");
        } else if (key == "bases") {
            if (raw.empty()) basesBlock = true;
            else if (raw.size() >= 2 && raw.front() == '[' && raw.back() == ']') {
                for (const auto& it : KooRemapper::yamlFlowListItems(raw.substr(1, raw.size() - 2)))
                    if (!it.empty()) bases.push_back(it);
            } else bases.push_back(val);
        } else unknown.push_back(key);
    }
    if (!unknown.empty()) {
        std::string ks;
        for (const auto& k : unknown) ks += (ks.empty() ? "" : ", ") + k;
        console.error(tag + "모르는 키: " + ks + " — model · variables · candidates · bases · output · report(선택) · flatten_includes(선택)만 받는다");
        return 1;
    }
    if (!bad.empty()) {
        for (const auto& b : bad) console.error(tag + b);
        return 1;
    }
    if (model.empty() || variables.empty() || candidates.empty() || output.empty()) {
        console.error(tag + "model(기준 덱) · variables(변수 정의 JSON) · candidates(후보 JSON) · output(산출 뿌리 폴더)이 있어야 합니다");
        return 1;
    }
    const std::string dir = KooRemapper::deckscan::dirOf(yamlFile);
    auto res = [&](const std::string& p) { return KooRemapper::yamlResolvePath(dir == "." ? std::string() : dir, p); };
    model = res(model);
    variables = res(variables);
    candidates = res(candidates);
    output = res(output);
    if (!report.empty()) report = res(report);
    for (auto& b : bases) b = res(b);

    Report rep;
    auto problem = [&](const std::string& kind, const std::string& d) { rep.problems.push_back({kind, d}); };
    // 보고 자리 — report 를 주면 그 자리 · 아니면 <일괄 폴더>/deck_variants.json(일괄 열쇠를 알기 전에 거절하면 <output>/deck_variants.json)
    std::string reportPath = report.empty() ? (fs::path(output) / "deck_variants.json").string() : report;
    KooRemapper::staged_write::StagedFiles staged;
    std::vector<KooRemapper::output_guard::Input> reads = KooRemapper::output_guard::modelInputs(model);
    reads.push_back({yamlFile, "설정 YAML"});
    reads.push_back({variables, "variables"});
    reads.push_back({candidates, "candidates"});
    auto writeReport = [&]() {
        std::string why;
        if (KooRemapper::output_guard::findClash({reportPath}, reads, why)) {
            console.error(tag + "보고 자리 — " + why + " — 보고를 쓰지 않았다(report 를 다른 이름으로 주라)");
            return false;
        }
        std::error_code ec;
        fs::create_directories(fs::path(reportPath).parent_path().empty() ? fs::path(".") : fs::path(reportPath).parent_path(), ec);
        if (!staged.writeText(reportPath, reportJson(rep), why) || !staged.commit(reportPath, why)) {
            console.error(tag + "보고를 쓸 수 없다: " + reportPath + " (" + why + ")");
            return false;
        }
        console.println(tag + "Report: " + reportPath);
        return true;
    };
    auto refuse = [&](const std::string& why) {
        rep.ok = false;
        for (const auto& w : rep.warnings) console.warning(tag + w.detail);
        for (const auto& p : rep.problems) console.error(tag + p.kind + " — " + p.detail);
        writeReport();
        console.error(tag + why);
        return 1;
    };

    // ── 정의 · 후보 · 기저 ────────────────────────────────────────────────
    std::string text;
    std::vector<vr::Variable> vars;
    std::vector<vr::Candidate> cands;
    // JSON 입력 맨 앞의 UTF-8 BOM 은 떼고 경고 한 줄(다른 JSON 입력과 같은 꼴 — 2026-12-03 D15 · json::stripBom)
    auto bomOff = [&](std::string& t, const std::string& path) {
        if (KooRemapper::json::stripBom(t)) rep.warnings.push_back({"json_bom", KooRemapper::json::bomWarning(path)});
    };
    if (!readFile(variables, text)) problem("variables_read", "변수 정의를 열지 못했다: " + variables);
    else { bomOff(text, variables); vr::parseVariables(text, vars, rep.problems); }
    if (!readFile(candidates, text)) problem("candidates_read", "후보 목록을 열지 못했다: " + candidates);
    else { bomOff(text, candidates); vr::parseCandidates(text, cands, rep.problems); }
    std::vector<vr::Basis> basisStore(bases.size());
    std::map<std::string, const vr::Basis*> basisOf;
    std::vector<vr::BasisDigest> digests;
    for (size_t k = 0; k < bases.size(); ++k) {
        reads.push_back({bases[k], "기저 머리"});
        std::string head;
        if (!readFile(bases[k], head)) { problem("basis_read", "기저 머리를 열지 못했다: " + bases[k]); continue; }
        vr::Basis& b = basisStore[k];
        b.headSha256 = KooRemapper::util::sha256Hex(head);   // 받은 바이트 그대로(일괄 열쇠)
        bomOff(head, bases[k]);
        std::vector<vr::Problem> bp;
        if (!vr::parseBasisHead(head, b.head, bp)) {
            for (auto& p : bp) problem(p.kind, bases[k] + " — " + p.detail);
            continue;
        }
        const std::string bin = (fs::path(bases[k]).parent_path() / b.head.field).string();
        reads.push_back({bin, "기저 변위장"});
        std::string bytes;
        if (!readFile(bin, bytes)) { problem("basis_read", "기저 변위장을 열지 못했다: " + bin); continue; }
        const std::string sha = KooRemapper::util::sha256Hex(bytes);
        if (sha != b.head.fieldSha256 || static_cast<long long>(bytes.size()) != b.head.fieldBytes) {
            problem("basis_sha", bin + " — 지문 · 바이트(" + sha.substr(0, 12) + " · " + std::to_string(bytes.size()) + ")가 머리의 files(" + b.head.fieldSha256.substr(0, 12) +
                                     " · " + std::to_string(b.head.fieldBytes) + ")와 다르다");
            continue;
        }
        std::string err;
        if (!KooRemapper::carryover::readField(bytes, b.head.head, b.field, err)) { problem("basis_field", bin + " — " + err); continue; }
        if (basisOf.count(b.head.variable)) { problem("basis_duplicate", "변수 " + b.head.variable + " 의 기저가 둘이다(" + bases[k] + ")"); continue; }
        basisOf[b.head.variable] = &b;
        digests.push_back({b.head.variable, b.headSha256, sha});
    }
    // 기저 ↔ morph_basis 변수 짝
    std::set<std::string> morphNames;
    for (const auto& v : vars) {
        if (v.kind != vr::VarKind::MorphBasis) continue;
        morphNames.insert(v.name);
        auto it = basisOf.find(v.name);
        if (it == basisOf.end()) { problem("basis_missing", "변수 " + v.name + " — morph_basis 인데 기저(bases — 머리의 variable 이 " + v.name + ")가 없다"); continue; }
        const auto& h = it->second->head;
        if (!v.unit.empty() && v.unit != h.unit) problem("basis_unit", "변수 " + v.name + " — 정의의 unit 「" + v.unit + "」 와 기저의 unit 「" + h.unit + "」 이 다르다");
        if (v.hasBaseline && vr::NormValue{v.baseline}.num() != h.baseline)
            problem("basis_baseline", "변수 " + v.name + " — 정의의 baseline " + vr::canonicalJson(v.baseline) + " 이 기저의 baseline " + vr::pyFloatRepr(h.baseline) +
                                          " 과 다르다(기저는 그 기준에서 잰 변위다)");
    }
    for (const auto& [n, b] : basisOf) {
        (void)b;
        if (!morphNames.count(n)) problem("basis_unused", "기저 " + n + " — 그 이름의 morph_basis 변수가 정의에 없다");
    }
    // 기준 덱 — 지문 · 인클루드 닫힘
    std::string deckBytes;
    if (!readFile(model, deckBytes)) problem("deck_read", "기준 덱을 열지 못했다: " + model);
    else rep.deckSha = KooRemapper::util::sha256Hex(deckBytes);
    {
        const auto c = KooRemapper::include_closure::readPaths(model);
        const std::string ddir = KooRemapper::deckscan::dirOf(model);
        for (const auto& file : c.files) {
            KooRemapper::carryover::IncludeEntry e;
            e.relpath = KooRemapper::util::relpathOf(file.path, ddir);
            std::string b;
            e.sha256 = readFile(file.path, b) ? KooRemapper::util::sha256Hex(b) : "(읽지 못했다)";
            rep.includes.push_back(e);
        }
        if (!c.complete()) problem("deck_includes", "기준 덱의 인클루드 닫힘을 다 읽지 못했다(찾지 못한 이름 · 따라가지 않은 꼴) — 덱을 고친 뒤 다시 돌려라");
        else if (!c.files.empty() && !flatten)
            problem("deck_includes", "기준 덱에 인클루드가 " + std::to_string(c.files.size()) +
                                         " 개 있다 — 후보 덱은 다른 폴더(<output>/<일괄 열쇠>/)에 쓰여 *INCLUDE 이름이 어긋난다 · flatten_includes: true 로 펼친 한 파일로 짓는다");
    }
    for (const auto& [n, b] : basisOf) {
        if (rep.deckSha.empty()) break;
        if (b->head.baseDeckSha256 != rep.deckSha)
            problem("basis_deck_sha", "기저 " + n + " — base_deck_sha256(" + b->head.baseDeckSha256.substr(0, 12) + ")이 기준 덱(" + rep.deckSha.substr(0, 12) + ")과 다르다 — 이 덱의 기저가 아니다" +
                                          (deckBytes.compare(0, 3, "\xEF\xBB\xBF") == 0
                                               ? std::string(" · 이 덱은 UTF-8 BOM 으로 시작한다 — 기저를 낸 덱에 BOM 이 없었다면 그 세 바이트만으로 지문이 다르다(이월 적용 deck_sha 와 같은 규칙)")
                                               : std::string()));
        bool same = b->head.deckIncludes.size() == rep.includes.size();
        for (size_t k = 0; same && k < rep.includes.size(); ++k)
            same = b->head.deckIncludes[k].relpath == rep.includes[k].relpath && b->head.deckIncludes[k].sha256 == rep.includes[k].sha256;
        if (!same) problem("basis_deck_includes", "기저 " + n + " — deck.includes 가 기준 덱의 인클루드 닫힘과 다르다(차례 · 상대 경로 · sha256)");
    }
    // 변수 보고 줄
    for (const auto& v : vars) {
        std::string l = "{\"name\": " + q(v.name) + ", \"kind\": " + q(v.kind == vr::VarKind::MorphBasis ? "morph_basis" : "deck_param");
        if (v.kind == vr::VarKind::DeckParam) l += ", \"param\": " + q(v.paramText) + ", \"target\": " + q(v.target.text);
        auto it = basisOf.find(v.name);
        if (it != basisOf.end()) {
            const auto& h = it->second->head;
            l += ", \"basis\": {\"sha256\": " + q(it->second->headSha256) + ", \"field_sha256\": " + q(h.fieldSha256) + ", \"valid\": [" + vr::pyFloatRepr(h.validLo) + ", " +
                 vr::pyFloatRepr(h.validHi) + "], \"nonlinearity\": " + vr::pyFloatRepr(h.nonlinearity) + "}";
        }
        rep.varLines.push_back(l + "}");
    }
    if (!rep.problems.empty()) return refuse("정의 · 후보 · 기저에서 " + std::to_string(rep.problems.size()) + " 건이 걸렸다 — 덱을 하나도 짓지 않았다");

    // ── 기준 덱을 한 번 읽는다 · 덱과 대조 ─────────────────────────────────
    console.println(tag + "Model     : " + model);
    console.println(tag + "Variables : " + std::to_string(vars.size()) + " · Candidates : " + std::to_string(cands.size()) + " · Bases : " + std::to_string(bases.size()));
    KooRemapper::ModelAssembler base;
    for (const auto& in : reads) base.noteInput(in.path, in.role);
    base.setFlattenIncludes(flatten);
    vr::DeckFacts facts;
    facts.configDir = dir == "." ? std::string() : dir;   // op 처리 안의 상대 경로 — 설정 YAML 폴더 기준(assemble 과 같다)
    std::string internal;
    try {
        if (!base.loadBaseModel(model)) { problem("deck_read", base.getErrorMessage()); return refuse("기준 덱을 읽지 못했다 — 덱을 짓지 않았다"); }
        if (!base.variantPrecheck(vars, basisOf, facts, rep.problems))
            return refuse("덱과 대조에서 " + std::to_string(rep.problems.size()) + " 건이 걸렸다 — 덱을 하나도 짓지 않았다");
    } catch (const std::exception& e) {
        internal = e.what();
    }
    if (!internal.empty()) { problem("internal_error", "사전 검사 안에서 예외가 났다(" + internal + ") — 이 op 의 결함이다"); return refuse("내부 오류로 멈췄다"); }

    for (const auto& n : facts.notes) rep.warnings.push_back(n);
    rep.batchKey = vr::batchKey(rep.deckSha, rep.includes, vars, digests, facts.keyFiles);
    const fs::path folder = fs::path(output) / rep.batchKey;
    rep.outputDir = folder.string();
    if (report.empty()) reportPath = (folder / "deck_variants.json").string();
    {
        std::error_code ec;
        fs::create_directories(folder, ec);
        if (ec || !fs::is_directory(folder)) { problem("output_dir", "산출 폴더를 만들지 못했다: " + folder.string() + (ec ? " (" + ec.message() + ")" : "")); return refuse("산출 폴더가 없다"); }
    }
    console.println(tag + "Batch key : " + rep.batchKey + " → " + folder.string());

    // ── 후보마다 ─────────────────────────────────────────────────────────
    std::map<std::string, size_t> builtHere;   // 이번 실행에서 지은 지문 → 행
    // 기준 형상 카드가 메시를 따라가지 못한 후보(변형 · 일부만 옮김) — 이미 있는 덱도 다시 말한다. 카드가 없는 덱은 메시를 읽지 않는다
    auto foamWarning = [&](const std::string& file, const std::string& text) { if (!text.empty()) rep.warnings.push_back({"foam_reference", file + " — " + text}); };
    for (const auto& c : cands) {
        Row w;
        w.hasId = c.hasId;
        w.id = c.id;
        w.source = c.source;
        std::map<std::string, vr::NormValue> nv;
        std::string why;
        if (!vr::normalizeValues(vars, c.values, nv, why)) {
            w.why = why;
            rep.rows.push_back(w);
            continue;
        }
        w.fingerprint = vr::candidateId(nv);
        {
            KooRemapper::json::Value obj;
            obj.type = KooRemapper::json::Value::Type::Object;
            for (const auto& [n, x] : nv) obj.obj.push_back({n, x.v});
            w.valuesJson = vr::canonicalJson(obj);
        }
        for (const auto& v : vars) {
            auto it = basisOf.find(v.name);
            if (v.kind == vr::VarKind::MorphBasis && it != basisOf.end()) w.nonlinearity[v.name] = it->second->head.nonlinearity;
        }
        w.file = w.fingerprint + ".k";
        const std::string deckPath = (folder / w.file).string();
        // 같은 값 지문 — 이번 실행에서 지었거나 폴더에 이미 있으면 다시 짓지 않는다(같은 일괄 열쇠 = 같은 덱 · 같은 정의 · 같은 기저)
        auto bh = builtHere.find(w.fingerprint);
        std::error_code ec;
        if (bh != builtHere.end() || fs::is_regular_file(deckPath, ec)) {
            // 이미 있는 덱은 기준과 번호 · 연결이 같은 덱이어야 받는다 — 비었거나 깨졌거나 다른 덱이면 다시 짓는다(적대적 검토 12-19 #3)
            std::string b, shapeWhy;
            if (bh != builtHere.end() || (readFile(deckPath, b) && !b.empty() && base.variantSameShape(deckPath, shapeWhy))) {
                if (b.empty()) readFile(deckPath, b);
                w.state = "existing";
                w.sha256 = KooRemapper::util::sha256Hex(b);
                w.bytes = static_cast<long long>(b.size());
                if (bh == builtHere.end()) foamWarning(w.file, KooRemapper::foamref::check("deck_variants", model, deckPath));
                rep.rows.push_back(w);
                continue;
            }
            rep.warnings.push_back({"existing_rebuilt", "같은 지문의 덱 " + w.file + " 이 " + (b.empty() ? std::string("비었거나 읽지 못했다") : shapeWhy) +
                                                            " — 다시 짓는다"});
        }
        std::string clash;
        if (KooRemapper::output_guard::findClash({deckPath}, reads, clash)) { w.why = clash; rep.rows.push_back(w); continue; }
        vr::Edits edits;
        if (!vr::buildEdits(vars, facts, basisOf, nv, edits, why)) { w.why = why; rep.rows.push_back(w); continue; }
        std::string tmp;
        try {
            KooRemapper::ModelAssembler a = base;   // 기준을 다시 읽지 않는다 — 읽은 모델의 사본
            if (!a.variantApply(edits, w.oc)) { w.why = w.oc.why; rep.rows.push_back(w); continue; }
            KooRemapper::staged_write::sweepStale(deckPath);
            if (!staged.reserve(deckPath, ".k", tmp, why)) { w.why = "산출 자리에 쓸 수 없다(" + why + ")"; rep.rows.push_back(w); continue; }
            a.setOpLabel("deck_variants");
            if (!a.writeOutput(tmp.substr(0, tmp.size() - 2))) {
                w.why = staged.unstage(a.getErrorMessage());
                staged.discard(deckPath);
                rep.rows.push_back(w);
                continue;
            }
            w.applied = true;
            if (!a.variantVerify(tmp, w.oc)) {
                w.why = staged.unstage(w.oc.why);
                staged.discard(deckPath);
                rep.rows.push_back(w);
                continue;
            }
            std::string b;
            readFile(tmp, b);
            w.sha256 = KooRemapper::util::sha256Hex(b);
            w.bytes = static_cast<long long>(b.size());
            for (const auto& m : a.infoMessages)   // 쓰기가 이미 견준 말(기준 형상 카드) — 카드 이름이 든 경고만
                if (const size_t at = m.find("[WARN] "); at != std::string::npos && m.find("*INITIAL_FOAM_REFERENCE_GEOMETRY") != std::string::npos) foamWarning(w.file, m.substr(at + 7));
            if (!staged.commit(deckPath, why)) {
                w.why = "덱을 바꿔 넣지 못했다(" + why + ")";
                w.sha256.clear();
                staged.discard(deckPath);
                rep.rows.push_back(w);
                continue;
            }
            w.state = "built";
            builtHere[w.fingerprint] = rep.rows.size();
            rep.rows.push_back(w);
        } catch (const std::exception& e) {
            if (!tmp.empty()) staged.discard(deckPath);
            w.why = std::string("이 후보를 짓는 안에서 예외가 났다(") + e.what() + ") — 이 op 의 결함이다";
            rep.rows.push_back(w);
        }
    }
    for (const auto& n : staged.takeNotes()) n.warn ? console.warning(tag + n.text) : console.println(tag + n.text);
    for (const auto& w : rep.warnings) console.warning(tag + w.detail);
    long long built = 0, existing = 0, refused = 0;
    for (const auto& w : rep.rows) {
        (w.state == "built" ? built : w.state == "existing" ? existing : refused)++;
        const std::string head = tag + (w.fingerprint.empty() ? std::string("(지문 없음)") : w.fingerprint) + " " + w.state;
        if (w.state == "refused") console.error(head + " — " + w.why);
        else console.println(head + (w.sha256.empty() ? "" : " · sha256 " + w.sha256.substr(0, 12)));
    }
    rep.ok = refused == 0;
    if (!writeReport()) return 1;
    const std::string sum = "built " + std::to_string(built) + " · existing " + std::to_string(existing) + " · refused " + std::to_string(refused);
    if (refused) {
        console.error(tag + "후보 " + std::to_string(refused) + " 개를 거절했다(" + sum + ") — 지은 덱은 남겼다 · 까닭은 보고의 candidates[].why");
        return 1;
    }
    console.println(tag + "Done -> " + folder.string() + " (" + sum + ")");
    return 0;
}
