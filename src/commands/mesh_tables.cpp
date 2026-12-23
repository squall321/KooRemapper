// 덱의 절점 · 요소 · 세트 멤버를 줄마다 표(TSV)로 내는 op — 플랫폼의 덱 표(OData)가 처음 청해질 때 부른다
//
// `decktables` 와 가른 까닭 — 이 표들은 덱만큼 크다(배터리 덱 절점 288만 · 요소 398만). 카드 표를 여는 사람이 그 값을 치르지 않게 따로 짓는다.
// 덱은 솔버 내보내기의 가운데 모델이 읽는다(solver_export::readAsWritten — 카드에 적힌 그대로: 요소의 절점은 카드의 칸 차례이고 유리의 같은 자리
// 절점도 합치지 않는다). 세트 멤버는 그 모델이 푼 것(_ADD · _GENERATE · _COLLECT 뒤)이다.
//
// 산출 — 빈 칸은 값이 없다(null)는 뜻이고, 칸의 차례는 아래 머리말 줄이 정본이다(플랫폼이 그 줄로 칸을 맞춘다).
//   <output>_nodes.tsv · <output>_elements.tsv · <output>_set_members.tsv · <output>_meshtables.json(줄 수와 못 담은 것)
#include "mesh_tables.h"

#include "cli/ConsoleOutput.h"
#include "deck_tables.h"
#include "export/ExportModel.h"
#include "parser/DeckWriter.h"
#include "parser/OutputGuard.h"
#include "util/MidNodeOrder.h"          // 옛 차례 10 절점 사면체 경고 한 줄

#include <charconv>
#include <fstream>
#include <map>
#include <string>
#include <tuple>
#include <unordered_map>
#include <vector>

using namespace KooRemapper;
using namespace KooRemapper::solver_export;

namespace {

constexpr int kNodeColumns = 20;      // 요소 한 줄의 절점 칸 — 더 많은 요소(27 · 40 · 64 절점)는 앞의 스물만 싣고 notes 에 적는다

// 표 파일 하나 — 글자를 모아 덩이로 쓴다(줄이 수백만이다)
class Tsv {
public:
    Tsv(const std::string& path, const std::string& header) : path_(path), out_(path, std::ios::binary), buf_(header) {}
    bool open() const { return out_.is_open(); }
    void row(size_t n) { buf_ += '\n'; whole(static_cast<long long>(n)); ++rows; }
    Tsv& text(const char* s) { buf_ += '\t'; buf_ += s; return *this; }
    Tsv& cell(long long v) { buf_ += '\t'; whole(v); return *this; }
    Tsv& cellIf(bool has, long long v) { buf_ += '\t'; if (has) whole(v); return *this; }
    Tsv& real(double v) {
        char b[40];
        buf_ += '\t';
        buf_.append(b, std::to_chars(b, b + sizeof(b), v).ptr);      // 가장 짧은 되읽힘 글자
        return *this;
    }
    Tsv& realIf(bool has, double v) { if (has) return real(v); buf_ += '\t'; return *this; }
    void flush() { if (buf_.size() > (1u << 20)) { out_ << buf_; buf_.clear(); } }
    bool finish(std::string& why) { buf_ += '\n'; out_ << buf_; return deck_write::finish(out_, path_, &why); }
    size_t rows = 0;

private:
    void whole(long long v) { char b[24]; buf_.append(b, std::to_chars(b, b + sizeof(b), v).ptr); }
    std::string path_;
    std::ofstream out_;
    std::string buf_;
};

// 종류 낱말 — Sets 표의 type 과 같은 낱말(세트의 멤버와 요소를 이 낱말로 잇는다)
const char* typeWord(Family f) {
    switch (f) {
        case Family::Solid:    return "SOLID";
        case Family::TShell:   return "TSHELL";
        case Family::Shell:    return "SHELL";
        case Family::Beam:     return "BEAM";
        case Family::Discrete: return "DISCRETE";
        case Family::Mass:     return "MASS";
        case Family::Seatbelt: return "SEATBELT";
        case Family::Plotel:   return "PLOTEL";
    }
    return "SOLID";
}
const char* typeWord(Set::Kind k) {
    switch (k) {
        case Set::Kind::Node:     return "NODE";
        case Set::Kind::Part:     return "PART";
        case Set::Kind::Segment:  return "SEGMENT";
        case Set::Kind::Solid:    return "SOLID";
        case Set::Kind::Shell:    return "SHELL";
        case Set::Kind::Beam:     return "BEAM";
        case Set::Kind::TShell:   return "TSHELL";
        case Set::Kind::Discrete: return "DISCRETE";
        case Set::Kind::Other:    break;
    }
    return "OTHER";
}

void writeNodes(const Model& m, Tsv& t) {
    std::unordered_map<int, const NodeFix*> fixed;
    for (const NodeFix& f : m.nodeFix) fixed.emplace(f.node, &f);
    for (const auto& n : m.nodes) {
        const auto it = fixed.find(n.id);
        const int tc = it == fixed.end() ? 0 : it->second->tc, rc = it == fixed.end() ? 0 : it->second->rc;
        t.row(static_cast<size_t>(n.id));
        t.real(n.x).real(n.y).real(n.z);
        t.cellIf(tc != 0, tc).cellIf(rc != 0, rc);
        t.flush();
    }
}

void writeElements(const Model& m, Tsv& t) {
    for (size_t i = 0; i < m.elems.size(); ++i) {
        const Elem& e = m.elems[i];
        const uint32_t ei = static_cast<uint32_t>(i);
        const int* n = m.nodesOf(e);
        const auto n3 = m.beamNode3.find(ei);
        const auto thic = m.shellThickness.find(ei);
        const auto mass = m.mass.find(ei);
        t.row(i + 1);
        t.text(typeWord(e.family)).cell(e.id).cellIf(e.pid > 0, e.pid).text(shapeName(e.shape));
        for (int k = 0; k < kNodeColumns; ++k) {
            const int v = k < e.n ? n[k] : k == 2 && n3 != m.beamNode3.end() ? n3->second : 0;
            t.cellIf(v > 0, v);
        }
        for (size_t k = 0; k < 4; ++k) t.realIf(thic != m.shellThickness.end(), thic != m.shellThickness.end() ? thic->second[k] : 0);
        t.realIf(mass != m.mass.end(), mass != m.mass.end() ? mass->second : 0);
        t.flush();
    }
}

void writeSetMembers(const Model& m, Tsv& t) {
    for (const Set& s : m.sets) {
        if (!s.resolved) continue;
        for (const int id : s.ids) {
            t.row(t.rows + 1);
            t.text(typeWord(s.kind)).cell(s.id).cell(id);
            for (int k = 0; k < 4; ++k) t.cellIf(false, 0);
            t.flush();
        }
        for (const auto& g : s.segments) {
            t.row(t.rows + 1);
            t.text(typeWord(s.kind)).cell(s.id).cellIf(false, 0);
            for (const int v : g) t.cellIf(v > 0, v);
            t.flush();
        }
    }
}

// 표가 담지 못한 것 — 같은 키워드 · 같은 까닭은 한 줄로 모으고 첫 자리를 적는다
std::vector<std::pair<const char*, std::string>> notesOf(const Model& m) {
    std::vector<std::vector<const Mark*>> marks(m.deck.blocks.size());
    for (const Mark& k : m.marks)
        if (!k.mesh && k.block >= 0) marks[static_cast<size_t>(k.block)].push_back(&k);
    std::vector<size_t> kept(m.deck.blocks.size(), 0);
    size_t wide = 0;
    for (const Elem& e : m.elems) {
        if (e.block >= 0) ++kept[static_cast<size_t>(e.block)];
        wide += e.n > kNodeColumns;
    }
    struct Seen { size_t blocks = 0, cards = 0; std::string at; };
    std::map<std::tuple<std::string, std::string>, Seen> seen;
    std::vector<std::tuple<const char*, std::string, std::string>> order;
    const auto add = [&](const char* kind, const Block& b, const std::string& why, size_t cards) {
        Seen& s = seen[{b.keyword, why}];
        if (!s.blocks++) {
            const size_t cut = b.file.find_last_of("/\\");
            s.at = (cut == std::string::npos ? b.file : b.file.substr(cut + 1)) + ":" + std::to_string(b.line);
            order.emplace_back(kind, b.keyword, why);
        }
        s.cards += cards;
    };
    for (size_t bi = 0; bi < m.deck.blocks.size(); ++bi) {
        const Block& b = m.deck.blocks[bi];
        if (b.begin == b.end || b.empty) continue;
        const bool elem = b.keyword.rfind("*ELEMENT_", 0) == 0;
        const char* kind = elem ? "element" : b.keyword.rfind("*SET_", 0) == 0 ? "set" : b.keyword == "*NODE" ? "node" : nullptr;
        if (!kind) continue;
        if (elem && !kept[bi] && marks[bi].empty()) add(kind, b, "이 표가 읽지 않는 요소 키워드다 — 그 요소는 Elements 에 없다", 0);
        else if (elem && kept[bi] < b.items) add(kind, b, "읽지 못해 Elements 에 없는 카드가 있다", b.items - kept[bi]);
        for (const Mark* k : marks[bi]) add(kind, b, k->why, 0);
    }
    std::vector<std::pair<const char*, std::string>> out;
    for (const auto& [kind, keyword, why] : order) {
        const Seen& s = seen[{keyword, why}];
        out.emplace_back(kind, keyword + " — " + why + (s.cards ? "(" + std::to_string(s.cards) + " 장)" : "") + " · " + s.at +
                                   (s.blocks > 1 ? " 부터 블록 " + std::to_string(s.blocks) + " 개" : ""));
    }
    if (wide) out.emplace_back("element", "절점이 " + std::to_string(kNodeColumns) + " 개를 넘는 요소 " + std::to_string(wide) + " 개 — 앞의 " + std::to_string(kNodeColumns) + " 개만 n1 … 에 있다");
    return out;
}

}  // namespace

int runMeshTables(const std::string& yamlFile, ConsoleOutput& console) {
    std::string model, output;
    if (!deckTablesConfig("meshtables", yamlFile, model, output, console)) return 1;
    const std::string js = output + "_meshtables.json", np = output + "_nodes.tsv", ep = output + "_elements.tsv", sp = output + "_set_members.tsv";
    if (output_guard::refuse("meshtables", {js, np, ep, sp}, output_guard::configAndModel(yamlFile, model), console)) return 1;

    Model m;
    std::string why;
    if (!readAsWritten(model, m, why)) { console.error("[meshtables] " + why); return 1; }

    std::string cols;
    for (int k = 1; k <= kNodeColumns; ++k) cols += "\tn" + std::to_string(k);
    size_t counts[3] = {0, 0, 0};
    const struct { const std::string& path; std::string header; void (*write)(const Model&, Tsv&); } files[3] = {
        {np, "nid\tx\ty\tz\ttc\trc", writeNodes},
        {ep, "row\ttype\teid\tpid\tshape" + cols + "\tthic1\tthic2\tthic3\tthic4\tmass", writeElements},
        {sp, "row\ttype\tsid\tmember\tn1\tn2\tn3\tn4", writeSetMembers}};
    for (size_t k = 0; k < 3; ++k) {
        Tsv t(files[k].path, files[k].header);
        if (!t.open()) { console.error("Cannot write: " + files[k].path); return 1; }
        files[k].write(m, t);
        if (!t.finish(why)) { console.error("[meshtables] 표 쓰기가 멈췄다: " + why); return 1; }
        counts[k] = t.rows;
    }
    const auto notes = notesOf(m);
    std::ofstream o(js, std::ios::binary);
    if (!o.is_open()) { console.error("Cannot write: " + js); return 1; }
    o << "{\"format\": \"koorm-mesh-tables\", \"version\": 1, \"nodes\": " << counts[0] << ", \"elements\": " << counts[1] << ", \"set_members\": " << counts[2]
      << ",\n \"notes\": [";
    for (size_t i = 0; i < notes.size(); ++i)
        o << (i ? ",\n  " : "\n  ") << "{\"row\": " << i + 1 << ", \"kind\": \"" << notes[i].first << "\", \"text\": " << deckTablesText(notes[i].second) << "}";
    o << "]}\n";
    if (!deck_write::finish(o, js, &why)) { console.error("[meshtables] JSON 쓰기가 멈췄다: " + why); return 1; }
    for (const auto& n : notes) console.warning("[meshtables] " + n.second);
    if (const std::string w = midorder::tet10OrderWarning(model); !w.empty()) console.warning("[meshtables] " + w);
    console.info("[meshtables] nodes " + std::to_string(counts[0]) + " · elements " + std::to_string(counts[1]) + " · set_members " + std::to_string(counts[2]));
    console.success("[meshtables] Tables -> " + output + "_nodes.tsv · _elements.tsv · _set_members.tsv");
    return 0;
}
