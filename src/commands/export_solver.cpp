// LS-DYNA 덱을 다른 솔버가 읽는 파일로 내고, 카드마다 「그대로 · 근사 · 못 옮김 · 뜻 없음」 을 보고하는 op(사용자 결정 2026-12-22).
//
// 차례 — 덱을 펼쳐 가운데 모델로 읽는다(src/export/ExportModel) → 대상의 쓰는 쪽이 무엇을 어떻게 옮길지 정한다(plan) → 대장을 닫는다(약속만 하고
// 옮기지 않은 카드는 못 옮김) → strict 면 근사 · 못 옮김이 하나라도 있을 때 여기서 멈춘다 → 파일을 쓴다(emit) → 보고를 쓴다.
// ANSYS 는 시간에 따른 하중 · 초기 속도 · 해석 설정을 둘째 파일(<산출>_loads.inp)로 따로 낸다 — 그런 하중이 없는 덱이면 짓지 않는다(사용자 결정 2026-12-22).
// 종료 코드 — 0 모두 옮겼거나 뜻이 없는 카드뿐 · 3 파일을 썼지만 근사나 못 옮김이 있다 · 1 쓰지 않았다(strict 에서 3 자리가 1 이다).
#include "export_solver.h"

#include "cli/ConsoleOutput.h"
#include "cli/Version.h"
#include "core/Platform.h"
#include "export/ExportTarget.h"
#include "parser/DeckWriter.h"
#include "parser/OutputGuard.h"
#include "util/StagedWrite.h"
#include "util/StrictJson.h"
#include "util/Utf8.h"
#include "util/YamlComment.h"
#include "util/YamlLogicalLines.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <map>
#include <memory>
#include <set>
#include <sstream>
#include <string>
#include <vector>

using namespace KooRemapper;
using namespace KooRemapper::solver_export;

namespace {

struct Config {
    std::string model, target, output, report;
    bool strict = false;
};

bool parseYaml(const std::string& path, Config& c, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 구조를 믿을 수 없다 — 파싱 전에 거른다
        std::string tabLine;
        if (yamlScanTabIndent(path, tabLine)) { console.error(yamlTabIndentMessage(kExportSolverOp, tabLine)); return false; }
    }
    YamlKeyGuard keyGuard("export_solver", {"model", "input", "target", "output", "report", "strict"});
    YamlIn f(path);
    if (!f.is_open()) { console.error(f.error().empty() ? "Cannot open: " + path : f.error()); return false; }
    yamlSkipBOM(f);
    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back() == '\r') ln.pop_back();
        const std::string t = yamlTrimEdges(ln);
        if (t.empty() || t[0] == '#') continue;
        const size_t cp = t.find(':');
        if (cp == std::string::npos) continue;
        const std::string key = yamlTrimEdges(t.substr(0, cp));
        const std::string val = yamlDecodeQuotedScalar(yamlTrimEdges(yamlStripComment(t.substr(cp + 1))));
        if (const auto w = keyGuard.check(key); !w.empty()) console.warning(w);
        if (key == "model" || key == "input") c.model = val;
        else if (key == "target") c.target = val;
        else if (key == "output") c.output = val;
        else if (key == "report") c.report = val;
        else if (key == "strict") {
            if (val.empty()) continue;
            bool ok = false;
            c.strict = yamlBoolValue(val, ok);
            if (!ok) { console.error("strict 는 true 또는 false 여야 한다: " + val); return false; }
        }
    }
    return true;
}

std::string q(const std::string& s) { return json::quote(util::validUtf8(s)); }

// JSON 의 수 — 되읽어 같은 값(「3.」 처럼 점으로 끝나는 글은 JSON 이 아니다)
std::string number(double v) {
    if (!std::isfinite(v)) return "null";
    const std::string s = real(v);
    return s.back() == '.' ? s + "0" : s;
}

std::string qList(const std::vector<std::string>& v) {
    std::string o = "[";
    for (size_t i = 0; i < v.size(); ++i) o += (i ? ", " : "") + q(v[i]);
    return o + "]";
}

// 파일 머리에 넣는 글은 ASCII 만 — 대상 솔버가 주석 속 다른 글자를 어떻게 읽는지 확인하지 않았다. 덱 제목은 보고 JSON 에 그대로 있다
std::string ascii(const std::string& s) {
    std::string o;
    for (char ch : s) {
        const unsigned char u = static_cast<unsigned char>(ch);
        if (u >= 0x20 && u < 0x7F) o += ch;
        else if (o.empty() || o.back() != '?') o += '?';
    }
    return o;
}

struct KeywordSum {
    size_t blocks = 0, n[4] = {0, 0, 0, 0}, items = 0, wrote = 0;
    bool inTable = false;
    std::string source;
    std::vector<std::string> why;
};

std::map<std::string, KeywordSum> byKeyword(const Ledger& led) {
    std::map<std::string, KeywordSum> out;
    for (size_t i = 0; i < led.entries().size(); ++i) {
        const auto& e = led.entries()[i];
        KeywordSum& k = out[led.blocks()[i].keyword];
        ++k.blocks;
        ++k.n[static_cast<size_t>(e.cls)];
        k.items += e.items;
        k.wrote += std::min(e.wrote, e.items);
        k.inTable = e.inTable;
        if (e.rule && e.rule->source) k.source = e.rule->source;
        for (const auto& w : e.why)
            if (k.why.size() < 20 && std::find(k.why.begin(), k.why.end(), w) == k.why.end()) k.why.push_back(w);
    }
    return out;
}

// 콘솔 한 줄에 쓸 까닭 — 앞의 셋까지(전부는 보고에 있다)
std::string brief(const std::vector<std::string>& why) {
    std::string o;
    for (size_t i = 0; i < why.size() && i < 3; ++i) o += (i ? " / " : "") + why[i];
    return why.size() > 3 ? o + " / … (보고에 " + std::to_string(why.size()) + " 가지)" : o;
}

// 카드의 첫 &변수 — 없으면 빈 글. 낱말이 & 로 시작할 때만 변수다(제목의 「R&D」 · 「A & B」 는 아니다)
std::string variableIn(const Deck& d, const Block& b) {
    for (size_t i = b.begin + 1; i < b.end; ++i) {
        const std::string l = d.lines[i].substr(0, d.lines[i].find('$'));
        for (size_t p = l.find('&'); p != std::string::npos; p = l.find('&', p + 1)) {
            size_t z = p + 1;
            while (z < l.size() && (std::isalnum(static_cast<unsigned char>(l[z])) || l[z] == '_')) ++z;
            if (z > p + 1 && !std::isdigit(static_cast<unsigned char>(l[p + 1])) && (p == 0 || !std::isalpha(static_cast<unsigned char>(l[p - 1])))) return l.substr(p, z - p);
        }
    }
    return std::string();
}

// 이 명령이 쓴 하중 파일인가 — 첫 줄의 표지로 안다
bool ourLoads(const std::string& path) {
    std::ifstream in(path);
    std::string first;
    return std::getline(in, first) && first == kSecondMark;
}

std::vector<std::string> fileHead(const Target& t, const Model& m, const Ledger& led) {
    std::vector<std::string> h;
    if (modelOnly(t, m))
        h.push_back(std::string("MODEL ONLY - ") + (m.deck.analysisUnread.empty() ? t.label + std::string(" cannot solve this deck's analysis type (") + analysisName(m.deck.analysis) + ")" : "the field that sets this deck's analysis type could not be read (" + ascii(m.deck.analysisUnread) + ")") +
                    ": the analysis settings and the end time were left out");
    h.push_back(std::string("KooRemapper ") + kVersion + " " + kExportSolverOp + " - LS-DYNA deck exported for " + t.label);
    h.push_back("source deck: " + ascii(Platform::getFilename(m.deck.path)) + (m.deck.title.empty() ? "" : " - title: " + ascii(m.deck.title)));
    h.push_back("units: unchanged (the deck's own consistent units)");
    h.push_back("cards: " + std::to_string(led.entries().size()) + " blocks - exact " + std::to_string(led.count(Cls::Exact)) + ", approx " +
                std::to_string(led.count(Cls::Approx)) + ", dropped " + std::to_string(led.count(Cls::Dropped)) + ", ignored " +
                std::to_string(led.count(Cls::Ignored)));
    for (const Cls c : {Cls::Approx, Cls::Dropped}) {
        std::string line;
        for (const auto& [kw, k] : byKeyword(led)) {
            const size_t n = k.n[static_cast<size_t>(c)];
            if (!n) continue;
            const std::string item = ascii(kw) + " (" + std::to_string(n) + ")";
            if (line.size() + item.size() > 100) { h.push_back(line + ","); line.clear(); }
            line += (line.empty() ? std::string("  ") + clsName(c) + ": " : std::string(", ")) + item;
        }
        if (!line.empty()) h.push_back(line);
    }
    h.push_back(std::string("checked with: ") + t.checked);
    for (auto& l : h) if (l.size() > 200) l.resize(200);   // 긴 파일 이름 · 제목 — Abaqus 의 한 줄은 256 글자까지다
    return h;
}

std::string reportJson(const Config& c, const Target* t, const Model* m, const Ledger* led, const Writer* w, int rc, bool written, const std::string& error, const std::string& second = std::string()) {
    std::ostringstream o;
    o << "{\n";
    if (m && t) {      // 맨 앞에 — 풀지 못하는 해석이면 이 파일로는 그 결과를 얻지 못한다
        const bool only = modelOnly(*t, *m);
        o << "  \"analysis\": {\"type\": " << q(analysisName(m->deck.analysis)) << ", \"model_only\": " << (only ? "true" : "false") << ", \"note\": " << (only ? q(modelOnlyWhy(*m)) : std::string("null")) << "},\n";
    }
    o << "  \"format\": \"kooremapper." << kExportSolverOp << "\",\n  \"version\": 1,\n  \"by\": " << q(std::string("KooRemapper ") + kVersion + "+" + buildCommit())
      << ",\n  \"model\": " << q(Platform::getFilename(c.model)) << ",\n  \"target\": " << q(c.target) << ",\n  \"output\": " << q(Platform::getFilename(c.output))
      << ",\n  \"loads_file\": " << (second.empty() ? std::string("null") : q(Platform::getFilename(second)))
      << ",\n  \"strict\": " << (c.strict ? "true" : "false") << ",\n  \"exit_code\": " << rc << ",\n  \"output_written\": " << (written ? "true" : "false")
      << ",\n  \"error\": " << (error.empty() ? std::string("null") : q(error)) << ",\n  \"units\": \"unchanged\",\n  \"checked\": " << (t ? q(t->checked) : std::string("null"));
    if (led) {
        o << ",\n  \"summary\": {\"blocks\": " << led->entries().size();
        for (const Cls k : {Cls::Exact, Cls::Approx, Cls::Dropped, Cls::Ignored}) o << ", \"" << clsName(k) << "\": " << led->count(k);
        o << ", \"outside_table\": " << led->outsideTable() << "}";
        o << ",\n  \"keywords\": [";
        bool first = true;
        for (const auto& [kw, k] : byKeyword(*led)) {
            o << (first ? "\n" : ",\n") << "    {\"keyword\": " << q(kw) << ", \"blocks\": " << k.blocks;
            for (const Cls x : {Cls::Exact, Cls::Approx, Cls::Dropped, Cls::Ignored}) o << ", \"" << clsName(x) << "\": " << k.n[static_cast<size_t>(x)];
            o << ", \"items\": " << k.items << ", \"written\": " << k.wrote << ", \"in_table\": " << (k.inTable ? "true" : "false") << ", \"why\": " << qList(k.why)
              << ", \"source\": " << (k.source.empty() ? std::string("null") : q(k.source)) << "}";
            first = false;
        }
        o << "\n  ],\n  \"cards\": [";
        for (size_t i = 0; i < led->entries().size(); ++i) {
            const auto& e = led->entries()[i];
            const auto& b = led->blocks()[i];
            o << (i ? ",\n" : "\n") << "    {\"keyword\": " << q(b.keyword) << ", \"file\": " << q(Platform::getFilename(b.file)) << ", \"line\": " << b.line
              << ", \"class\": \"" << clsName(e.cls) << "\", \"items\": " << e.items << ", \"written\": " << std::min(e.wrote, e.items) << ", \"why\": " << qList(e.why) << "}";
        }
        o << "\n  ]";
    }
    if (m) {
        std::map<std::string, size_t> shapes;
        std::map<int, std::map<std::string, size_t>> perPart;
        for (const Elem& e : m->elems) { ++shapes[shapeName(e.shape)]; if (e.pid > 0) ++perPart[e.pid][std::string(familyName(e.family)) + "." + shapeName(e.shape)]; }
        auto counts = [&](const std::map<std::string, size_t>& x) {
            std::string s = "{";
            for (const auto& [k, n] : x) s += (s.size() > 1 ? ", \"" : "\"") + k + "\": " + std::to_string(n);
            return s + "}";
        };
        o << ",\n  \"mesh\": {\"nodes\": " << m->nodes.size() << ", \"elements\": " << m->elems.size() << ", \"shapes\": " << counts(shapes)
          << ", \"parts\": " << m->parts.size() << ", \"sets\": " << m->sets.size() << "},\n  \"parts\": [";
        bool first = true;
        for (const auto& [pid, p] : m->parts) {
            const auto sec = m->sections.find(p.secid);
            const Section* sc = p.composite || sec == m->sections.end() ? nullptr : &sec->second;
            o << (first ? "\n" : ",\n") << "    {\"pid\": " << pid << ", \"title\": " << q(p.title) << ", \"secid\": " << p.secid << ", \"mid\": " << p.mid
              << ", \"section\": " << (p.composite ? q("*PART_COMPOSITE") : sc ? q(sc->keyword) : std::string("null"))
              << ", \"elform\": " << (p.composite ? std::to_string(p.elform) : sc ? std::to_string(sc->elform) : std::string("null")) << ", \"thickness\": ";
            if (p.composite) o << "[" << number(p.compositeThickness) << "]";
            else if (sc && sc->keyword == "*SECTION_SHELL") o << "[" << number(sc->t[0]) << ", " << number(sc->t[1]) << ", " << number(sc->t[2]) << ", " << number(sc->t[3]) << "], \"nloc\": " << number(sc->nloc);
            else o << "null";
            o << ", \"kind\": \"" << partKindName(p.kind) << "\"";
            if (p.kind == PartKind::Glass) o << ", \"joined_nodes\": " << p.joinedNodes << ", \"join_tolerance\": " << number(p.joinTolerance);
            o << ", \"elements\": " << counts(perPart[pid]) << "}";
            first = false;
        }
        o << "\n  ],\n  \"warnings\": " << qList(m->warnings) << ",\n  \"keywords_after_end\": " << m->deck.afterEndBlocks;
    }
    const std::string detail = w ? w->detailJson() : std::string();
    o << ",\n  \"target_detail\": " << (detail.empty() ? std::string("null") : detail) << "\n}\n";
    return o.str();
}

}  // namespace

int runExportSolver(const std::string& yamlFile, ConsoleOutput& console) {
    Config c;
    if (!parseYaml(yamlFile, c, console)) return 1;
    {   // YAML 안의 상대 경로 = 그 YAML 파일이 있는 폴더 기준(매뉴얼 §3.1(a))
        const size_t cut = yamlFile.find_last_of("/\\");
        const std::string dir = cut == std::string::npos ? std::string() : yamlFile.substr(0, cut);
        for (std::string* p : {&c.model, &c.output, &c.report}) *p = yamlResolvePath(dir, *p);
    }
    std::string names;
    for (const Target* t : targets()) names += (names.empty() ? "" : " · ") + std::string(t->name);
    if (c.model.empty()) { console.error("model: 이 필요하다"); return 1; }
    if (c.target.empty()) { console.error("target: 이 필요하다 — " + names); return 1; }
    const Target* target = findTarget(c.target);
    if (!target) { console.error("모르는 target: " + c.target + " — " + names + " 가운데 하나여야 한다"); return 1; }
    auto stem = [](const std::string& p) {
        const size_t slash = p.find_last_of("/\\"), dot = p.find_last_of('.');
        return dot == std::string::npos || (slash != std::string::npos && dot < slash + 2) ? p : p.substr(0, dot);
    };
    if (c.output.empty()) c.output = stem(c.model) + "_" + target->name + target->ext;
    if (c.report.empty()) {                   // 산출 이름의 앞이 대상마다 같을 수 있다(a.inp · a.cdb) — 보고가 서로 덮지 않게 대상 이름을 넣는다
        const std::string base = stem(c.output), tag = std::string("_") + target->name;
        const bool named = base.size() > tag.size() && base.compare(base.size() - tag.size(), tag.size(), tag) == 0;
        c.report = base + (named ? "" : tag) + "_export.json";
    }
    const std::string second = *target->second ? stem(c.output) + target->second : std::string();
    std::vector<std::string> files{c.output, c.report};
    if (!second.empty()) files.push_back(second);
    if (output_guard::refuse(kExportSolverOp, files, output_guard::configAndModel(yamlFile, c.model), console)) return 1;

    staged_write::StagedFiles staged;
    auto notes = [&] { for (const auto& n : staged.takeNotes()) n.warn ? console.warning(n.text) : console.info(n.text); };
    std::vector<staged_write::Note> swept;
    for (const auto& p : files) staged_write::sweepStale(p, &swept);
    for (const auto& n : swept) n.warn ? console.warning(n.text) : console.info(n.text);

    Model model;
    std::unique_ptr<Writer> writer;
    std::unique_ptr<Ledger> led;
    // 쓰지 않고 끝낼 때 — 보고는 까닭과 함께 쓴다(산출 파일은 건드리지 않는다)
    auto refuse = [&](const std::string& why) {
        console.error(why + " — 산출 파일을 쓰지 않았다");
        staged.discardAll();
        std::string w;
        if (staged.writeText(c.report, reportJson(c, target, led ? &model : nullptr, led.get(), writer.get(), 1, false, why), w) && staged.commit(c.report, w))
            console.info("Report: " + c.report);
        else console.warning("보고를 쓰지 못했다 — " + w);
        notes();
        return 1;
    };

    std::string why;
    if (!buildModel(c.model, model, why, target->keepsCards)) return refuse(why);
    const bool particles = target->keepsCards && std::any_of(model.deck.blocks.begin(), model.deck.blocks.end(), [](const Block& b) { return !b.empty && b.keyword.rfind("*ELEMENT_SPH", 0) == 0; });      // 입자는 가운데 모델에 없다
    if (model.nodes.empty() || (model.elems.empty() && !particles)) {
        std::vector<std::string> lost;         // 읽는 쪽이 못 읽었다고 한 절점 · 요소 줄 — 대장을 짓기 전이라 보고의 카드 표에는 없다
        for (const Mark& k : model.marks)
            if (const std::string& kw = model.deck.blocks[static_cast<size_t>(k.block)].keyword; k.cls == Cls::Dropped && (kw == "*NODE" || kw.rfind("*ELEMENT_", 0) == 0)) lost.push_back(k.why);
        return refuse((model.nodes.empty() ? "절점이 없다 — 옮길 메시가 없다" : "옮길 수 있는 요소가 없다") + (lost.empty() ? std::string() : " — " + brief(lost)));
    }
    writer = target->make(model);
    if (target->keepsCards)                 // 덱의 카드를 그대로 남기는 대상 — 메시와 세트는 제 규칙이 말한다(가운데 모델이 풀지 못한 세트도 그대로 읽힐 수 있다)
        model.marks.erase(std::remove_if(model.marks.begin(), model.marks.end(), [&](const Mark& k) { return k.mesh || (!k.text && k.block >= 0 && model.deck.blocks[static_cast<size_t>(k.block)].keyword.rfind("*SET_", 0) == 0); }), model.marks.end());
    if (target->meshOnly) for (Mark& k : model.marks) if (k.value) k.cls = Cls::Ignored;     // 까닭은 남기고 분류는 올리지 않는다
    led = std::make_unique<Ledger>(model.deck.blocks, target->rules, model.marks);
    if (modelOnly(*target, model))
        for (size_t b = 0; b < model.deck.blocks.size(); ++b)
            if (model.deck.blocks[b].keyword == "*CONTROL_TERMINATION" || model.deck.blocks[b].keyword == "*CONTROL_TIMESTEP") led->drop(static_cast<int>(b), modelOnlyWhy(model));
    why = writer->plan(*led);
    if (!target->keepsCards && !target->meshOnly)      // 옮긴 카드에 변수가 있으면 그 칸은 읽지 못했다(덱의 글자를 남기는 대상만 *PARAMETER 를 푼다)
        for (size_t b = 0; b < model.deck.blocks.size(); ++b)
            if (const auto& e = led->entries()[b]; e.wrote && (e.cls == Cls::Exact || e.cls == Cls::Approx))
                if (const std::string v = variableIn(model.deck, model.deck.blocks[b]); !v.empty()) led->mark(static_cast<int>(b), Cls::Dropped, "변수 참조(" + v + ")가 있는 카드다 — 이 판은 이 대상으로 낼 때 변수를 값으로 풀지 않아 그 칸을 읽지 못했다");
    led->close();
    console.header(std::string("Export for ") + target->label + ": " + Platform::getFilename(c.model));
    console.info(std::to_string(model.nodes.size()) + " nodes, " + std::to_string(model.elems.size()) + " elements, " + std::to_string(model.parts.size()) +
                 " parts, " + std::to_string(model.sets.size()) + " sets");
    if (modelOnly(*target, model)) console.warning(modelOnlyWhy(model) + "(" + target->label + (model.deck.analysisUnread.empty() ? std::string(" · 덱은 ") + analysisName(model.deck.analysis) : std::string()) + ") — 해석 설정과 끝 시각을 뺐다");
    for (const std::string& w : model.warnings) console.warning(w);
    std::string sum;
    for (const Cls k : {Cls::Exact, Cls::Approx, Cls::Dropped, Cls::Ignored}) sum += (sum.empty() ? "" : " · ") + std::string(clsName(k)) + " " + std::to_string(led->count(k));
    console.info("카드 블록 " + std::to_string(led->entries().size()) + " — " + sum);
    for (const auto& [kw, k] : byKeyword(*led))
        if (k.n[2] + k.n[3]) console.warning(kw + " — " + (k.n[3] ? "dropped " + std::to_string(k.n[3]) : std::string()) + (k.n[3] && k.n[2] ? " · " : "") +
                                             (k.n[2] ? "approx " + std::to_string(k.n[2]) : std::string()) + (k.why.empty() ? "" : ": " + brief(k.why)));
    if (target->meshOnly) {                // 대상의 표가 뜻 없음이라 한 것 — 덱 틀 · 출력 요청(공용 표)은 세지 않는다
        size_t n = 0;
        std::map<std::string, size_t> left;
        for (size_t i = 0; i < led->entries().size(); ++i) {
            const auto& e = led->entries()[i];
            if (e.cls == Cls::Ignored && e.rule->cls == Cls::Ignored && std::any_of(target->rules.rows, target->rules.rows + target->rules.size, [&](const Rule& r) { return &r == e.rule; })) { ++n; ++left[led->blocks()[i].keyword]; }
        }
        std::string list;
        for (const auto& [kw, k] : left) list += (list.empty() ? "" : " · ") + kw + " " + std::to_string(k);
        if (n) console.info(std::string(target->label) + " 는 메시만 담는다 — 싣지 않은 카드 " + std::to_string(n) + " 장: " + list + "(까닭은 보고의 keywords)");
    }
    if (!why.empty()) return refuse(why);
    const bool lossless = led->lossless();
    if (c.strict && !lossless)
        return refuse("strict — 근사 " + std::to_string(led->count(Cls::Approx)) + " · 못 옮김 " + std::to_string(led->count(Cls::Dropped)) + " 블록이 있다");

    const std::vector<std::string> head = fileHead(*target, model, *led);
    const std::string loads = writer->second(Platform::getFilename(c.output), std::vector<std::string>(head.begin(), std::find_if(head.begin(), head.end(), [](const std::string& l) { return l.rfind("cards: ", 0) == 0; })));
    if (!loads.empty() && Platform::fileExists(second) && !ourLoads(second))
        return refuse("하중 파일의 자리에 이 명령이 쓰지 않은 파일이 있다(" + second + ") — 덮지 않는다. 그 파일을 옮기거나 output 이름을 바꾼다");
    std::string tmp;
    if (!staged.reserve(c.output, "", tmp, why)) return refuse("산출을 열 수 없다(" + c.output + ") — " + why);
    {
        std::ofstream out(tmp, std::ios::binary);
        if (!out.is_open()) return refuse("산출을 열 수 없다: " + c.output);
        writer->emit(out, head);
        if (!deck_write::finish(out, tmp, &why)) return refuse("산출을 쓰다 멈췄다 — " + staged.unstage(why));
    }
    if (!loads.empty() && !staged.writeText(second, loads, why)) return refuse("하중 파일을 쓰지 못했다(" + second + ") — " + staged.unstage(why));
    const int rc = lossless ? 0 : kExportSolverPartial;
    if (!staged.writeText(c.report, reportJson(c, target, &model, led.get(), writer.get(), rc, true, std::string(), loads.empty() ? std::string() : second), why)) return refuse("보고를 쓰지 못했다 — " + staged.unstage(why));
    {
        staged_write::CommitLock lock(c.output);
        if (!staged.commit(c.output, why) || (!loads.empty() && !staged.commit(second, why)) || !staged.commit(c.report, why)) return refuse("산출을 바꿔 넣지 못했다 — " + staged.unstage(why));
        for (const auto& n : lock.takeNotes()) n.warn ? console.warning(n.text) : console.info(n.text);
    }
    notes();
    if (loads.empty() && !second.empty()) {      // 하중이 없어진 덱 — 앞 실행의 하중 파일이 남으면 새 .cdb 와 짝으로 읽힌다
        const bool ours = ourLoads(second);
        if (ours && std::remove(second.c_str()) == 0) console.info("앞 실행의 하중 파일을 지웠다(이 덱에는 하중이 없다): " + second);
        else if (ours) console.warning("앞 실행의 하중 파일을 지우지 못했다 — 이 덱의 것이 아니다: " + second);
    }
    console.success("Output: " + c.output);
    if (!loads.empty()) console.info("하중 파일: " + second + " — .cdb 다음에 읽는다(ANSYS Mechanical 에서는 명령 개체에 붙인다)");
    console.info("Report: " + c.report);
    if (rc) console.warning("옮기지 못했거나 달라진 카드가 있다 — 종료 코드 3(보고의 keywords 를 보라)");
    return rc;
}
