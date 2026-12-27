// 초기응력 이력의 지문 · 적분점 수 · 관문 검사
#include "parser/Prestress.h"

#include "core/Platform.h"
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"
#include "parser/FoamReference.h"
#include "parser/IdRefs.h"
#include "parser/IncludeClosure.h"
#include "parser/MaterialIds.h"
#include "parser/PartCards.h"
#include "util/Sha256.h"
#include "util/YamlComment.h"
#include "util/ZipRead.h"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <unordered_map>

namespace KooRemapper {
namespace prestress {

std::string readBytes(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f.is_open()) throw std::runtime_error("열 수 없다: " + path);
    std::stringstream b;
    b << f.rdbuf();
    return b.str();
}

std::string field(double v, int width) {
    const size_t room = static_cast<size_t>(width) - 1;
    if (v == 0.0) v = 0.0;
    char buf[64];
    std::string best;
    double err = -1;
    const auto offer = [&](const std::to_chars_result& r) {
        if (r.ec != std::errc()) return;
        std::string s(buf, r.ptr);
        if (s.find_first_of(".eEn") == std::string::npos) s += ".0";
        if (s.size() > room) return;
        const double e = std::fabs(std::strtod(s.c_str(), nullptr) - v);
        if (err < 0 || e < err) { err = e; best = s; }
    };
    offer(std::to_chars(buf, buf + sizeof(buf), v));
    if (err != 0) {
        for (int p = width; p >= 0 && best.empty(); --p) offer(std::to_chars(buf, buf + sizeof(buf), v, std::chars_format::fixed, p));
        const std::string fixed = best;
        best.clear();
        const double fe = err;
        err = -1;
        for (int p = width; p >= 0 && best.empty(); --p) offer(std::to_chars(buf, buf + sizeof(buf), v, std::chars_format::scientific, p));
        if (best.empty() || (fe >= 0 && fe <= err)) best = fixed;
    }
    if (best.empty()) throw std::runtime_error("수를 칸에 적을 수 없다");
    return std::string(static_cast<size_t>(width) - best.size(), ' ') + best;
}

DeckView openDeck(const std::string& path) {
    DeckView d;
    Lines main;
    {
        std::ifstream f(path, std::ios::binary);
        if (!f.is_open()) throw std::runtime_error("덱을 열 수 없다: " + path);
        yamlSkipBOM(f);
        for (std::string l; std::getline(f, l);) { while (!l.empty() && l.back() == '\r') l.pop_back(); main.push_back(std::move(l)); }
    }
    main.resize(std::min(main.size(), deckscan::firstEndLine(main)));
    d.fw = deckFieldWidth(main);
    const auto clo = include_closure::readScan(path, main);
    d.files.push_back({Platform::getFilename(path), std::move(main)});
    for (const auto& f : clo.files) d.files.push_back({Platform::getFilename(f.path), f.lines});
    for (const auto& u : clo.unresolved) d.unread.push_back(u.name + "(" + u.why + ")");
    for (const auto& n : clo.notFollowed) d.unread.push_back(n.name.empty() ? n.keyword : n.name + "(" + n.keyword + ")");
    return d;
}

std::string materialSha(const DeckView& d, int mid) {
    for (const auto& file : d.files) {
        const auto scan = matids::scan(file.lines);
        const auto it = scan.defs.find(mid);
        if (it == scan.defs.end() || it->second.empty()) continue;
        const auto& b = scan.blocks[it->second.front().first];
        const auto& s = b.sets[it->second.front().second];
        std::string text = deckscan::kwBare(deckscan::keywordToken(file.lines[b.keyword]));
        const int w = keywordFieldWidth(file.lines[b.keyword], d.fw) >= 20 ? 20 : 10;
        for (size_t i = s.first; i <= s.last && i < file.lines.size(); ++i) {
            const std::string& l = file.lines[i];
            if (cardcut::isCommentLine(l) || cardcut::isBlank(l)) continue;
            std::string body;
            for (char c : l.substr(0, cards::cardLength(l, w))) if (c != ' ' && c != '\t' && c != '\r') body += c;
            text += "\n" + body;
        }
        return util::sha256Hex(text);
    }
    return std::string();
}

std::string cardSha(const Lines& lines, int fw) {
    std::string all;
    for (const auto& l : lines) {
        if (cardcut::isCommentLine(l) || cardcut::isBlank(l)) continue;
        const size_t end = l.find_last_not_of(" \t\r", cards::cardLength(l, fw >= 20 ? 20 : 10) - 1);
        all += l.substr(0, end + 1) + "\n";
    }
    return util::sha256Hex(all);
}

MeshPrint meshPrint(const Mesh& mesh, const std::set<int>& eids) {
    MeshPrint p;
    std::set<int> nodes;
    std::string text;
    for (int eid : eids) {
        const Element* e = mesh.getElement(eid);
        if (!e) continue;
        ++p.elements;
        text += "E " + std::to_string(eid);
        for (int n : mesh.cardNodes(*e)) { text += " " + std::to_string(n); if (n > 0) nodes.insert(n); }
        text += "\n";
    }
    const auto q = [](double v) { return std::to_string(std::llround(v * 1e6)); };
    for (int n : nodes) {
        const Node* nd = mesh.getNode(n);
        if (!nd) continue;
        ++p.nodes;
        text += "N " + std::to_string(n) + " " + q(nd->position.x) + " " + q(nd->position.y) + " " + q(nd->position.z) + "\n";
    }
    p.sha = util::sha256Hex(text);
    return p;
}

int solidSort(const DeckView& d) {
    int sort = 0;
    for (const auto& file : d.files)
        for (const auto& b : cardcut::blocks(file.lines)) {
            if (b.kw != "*CONTROL_SOLID" || b.data.empty()) continue;
            const auto c = cardcut::cut(file.lines[b.data[0]], keywordFieldWidth(file.lines[b.kwLine], d.fw) >= 20 ? 20 : 10);
            int v = 0;
            if (!c.f.empty() && cards::flagInt(c.f[0], v)) sort = v;
        }
    return sort;
}

int solidPoints(const Mesh& mesh, const Element& e, int esort) {
    const auto it = mesh.partSolidElform.find(e.partId);
    const int form = it == mesh.partSolidElform.end() ? 1 : it->second;
    const bool one = form == 0 || form == 1, eight = form == 2 || form == -1 || form == -2 || form == -18;
    switch (e.type) {
        case ElementType::HEX8:
            return one ? 1 : eight ? 8 : 0;
        case ElementType::PENTA6:
            if (form == 15) return 2;
            if (!one && !eight) return 0;
            if (esort % 10 == 1 || esort % 10 == 3) return 2;                 // 모두 ELFORM 15 로
            if (esort % 10 == 2 || esort % 10 == 4) return one ? 1 : 2;       // 한 점은 115, 완전 적분은 15
            return one ? 1 : 8;
        case ElementType::TET4:
            if (form == 10 || form == 13 || ((one || eight) && esort > 0)) return 1;
            return one ? 1 : eight ? 8 : 0;
        default:
            return 0;
    }
}

std::vector<StressCard> stressCards(const DeckView& d, std::vector<std::string>* unread) {
    std::vector<StressCard> out;
    for (const auto& file : d.files) {
        Lines sub;
        std::vector<size_t> at;   // sub 의 줄 → 파일의 줄
        bool in = false;
        for (size_t i = 0; i < file.lines.size(); ++i) {
            if (deckscan::isKeywordLine(file.lines[i])) {
                const std::string kw = deckscan::kwBare(deckscan::keywordToken(file.lines[i]));
                in = kw == "*INITIAL_STRESS_SOLID";
                if (kw == "*INITIAL_STRESS_SOLID_SET" && unread) unread->push_back(file.name + ":" + std::to_string(i + 1) + " " + kw);
            }
            if (in) { sub.push_back(file.lines[i]); at.push_back(i); }
        }
        if (sub.empty()) continue;
        const auto sc = idrefs::find(sub, d.fw, [](idrefs::Axis ax, int) { return ax == idrefs::Axis::Elem; });
        for (const auto& r : sc.refs) {
            StressCard c;
            c.eid = r.value;
            c.file = file.name;
            c.line = at[r.line] + 1;
            const auto cut = cardcut::cut(sub[r.line], keywordFieldWidth(sub[r.kwLine], d.fw) >= 20 ? 20 : 10);
            if (cut.f.size() > 1) cards::toInt(cut.f[1], c.nint);
            out.push_back(std::move(c));
        }
        if (sc.notChecked && unread) unread->push_back(file.name + " *INITIAL_STRESS_SOLID " + std::to_string(sc.notChecked) + " 블록(줄 수가 Card 1 과 맞지 않는다)");
    }
    return out;
}

std::set<int> referenceNodes(const DeckView& d) {
    std::set<int> n;
    for (const auto& file : d.files)
        for (const auto& r : foamref::rows(file.lines, d.fw).rows) n.insert(r.nid);
    return n;
}

namespace {

// 이력의 칸 — 없거나 꼴이 다르면 기본값
const json::Value* at(const json::Value& v, const char* k) { return v.type == json::Value::Type::Object ? v.get(k) : nullptr; }
std::string text(const json::Value& v, const char* k) { const auto* p = at(v, k); return p && p->type == json::Value::Type::String ? p->s : std::string(); }
long long whole(const json::Value& v, const char* k, long long no = 0) { const auto* p = at(v, k); return p && p->type == json::Value::Type::Int ? p->i : no; }
const std::vector<json::Value>& list(const json::Value& v, const char* k) {
    static const std::vector<json::Value> none;
    const auto* p = at(v, k);
    return p && p->type == json::Value::Type::Array ? p->arr : none;
}

std::string some(const std::vector<int>& v) {
    std::string s;
    for (size_t k = 0; k < v.size() && k < 5; ++k) s += (k ? ", " : "") + std::to_string(v[k]);
    return s + (v.size() > 5 ? " …" : "");
}

}  // namespace

Verdict check(const DeckView& d, const Mesh& mesh, const json::Value& m, const std::string& setinstallSha) {
    Verdict v;
    const auto block = [&](const std::string& code, size_t n, const std::string& detail) { v.blocks.push_back({code, n, detail}); };

    std::map<int, const json::Value*> stressParts, refParts;
    for (const auto& p : list(m, "parts")) (text(p, "method") == "refgeom" ? refParts : stressParts)[static_cast<int>(whole(p, "pid"))] = &p;

    // ── 응력 카드 ──────────────────────────────────────────────────────────
    std::vector<std::string> unread;
    const auto cards = stressCards(d, &unread);
    for (const auto& u : unread) v.warnings.push_back("초기응력 카드를 요소까지 읽지 못한 자리 — " + u + ". 그 안의 요소는 견주지 못했다");
    std::map<int, const StressCard*> first;
    std::vector<int> twice, badPoints;
    std::string twiceAt, badAt;
    const int esort = solidSort(d);
    std::set<int> nointForm;
    for (const auto& c : cards) {
        const auto [it, fresh] = first.emplace(c.eid, &c);
        if (!fresh) {
            if (twice.empty()) twiceAt = it->second->file + ":" + std::to_string(it->second->line) + " 과 " + c.file + ":" + std::to_string(c.line);
            twice.push_back(c.eid);
            continue;
        }
        const Element* e = mesh.getElement(c.eid);
        if (!e || e->type == ElementType::QUAD4 || mesh.thickShellIds.count(c.eid)) continue;
        const int want = solidPoints(mesh, *e, esort);
        if (want == 0) { nointForm.insert(e->partId); continue; }
        if (c.nint == want || (want == 1 && c.nint == 8)) continue;   // 한 점 요소에 여덟을 적으면 평균을 쓴다(Vol_I)
        if (badPoints.empty()) badAt = c.file + ":" + std::to_string(c.line) + " 은 " + std::to_string(c.nint) + " 점, 정식은 " + std::to_string(want) + " 점";
        badPoints.push_back(c.eid);
    }
    if (!twice.empty()) block("stress_twice", twice.size(), "같은 요소에 초기응력이 두 번 적혔다 — 요소 " + some(twice) + "(" + twiceAt + ")");
    if (!badPoints.empty()) block("points_mismatch", badPoints.size(), "적분점 수가 요소 정식과 맞지 않는다 — 요소 " + some(badPoints) + "(" + badAt + ")");
    for (int p : nointForm) v.warnings.push_back("파트 " + std::to_string(p) + " 의 요소 정식은 적분점 수를 알지 못해 견주지 않았다");

    // ── 기준 형상과 겹침 ──────────────────────────────────────────────────
    const std::set<int> refNodes = referenceNodes(d);
    const auto hasRef = [&](const Element& e) {
        bool all = !refNodes.empty();
        if (all) mesh.forEachElementNode(e, [&](int n) { all = all && refNodes.count(n) > 0; });
        return all;
    };
    std::vector<int> both;
    for (const auto& [eid, c] : first)
        if (const Element* e = mesh.getElement(eid); e && hasRef(*e)) both.push_back(eid);
    if (!both.empty()) block("stress_and_refgeom", both.size(), "한 요소에 초기응력과 기준 형상이 함께 있다 — 요소 " + some(both));

    // ── 요소 수 ────────────────────────────────────────────────────────────
    std::map<int, size_t> inDeck;
    std::set<int> eids;
    for (const auto& [eid, e] : mesh.elements) {
        const bool s = stressParts.count(e.partId) && first.count(eid), r = !s && refParts.count(e.partId) && hasRef(e);
        if (!s && !r) continue;
        ++inDeck[e.partId];
        ++(s ? v.stressElements : v.refgeomElements);
        eids.insert(eid);
    }
    bool counted = true;
    for (const auto* parts : {&stressParts, &refParts})
        for (const auto& [pid, p] : *parts) {
            const size_t want = static_cast<size_t>(std::max(0LL, whole(*p, "elements"))), have = inDeck.count(pid) ? inDeck[pid] : 0;
            if (want == have) continue;
            counted = false;
            block("count_mismatch", want > have ? want - have : have - want,
                  "파트 " + std::to_string(pid) + " — 이력은 " + (parts == &refParts ? "기준 형상" : "초기응력") + " 요소가 " + std::to_string(want) + " 개인데 덱에는 " + std::to_string(have) + " 개다" +
                      (have ? "" : "(파일이 빠졌다)"));
        }
    if (!d.unread.empty()) {
        std::string s;
        for (size_t k = 0; k < d.unread.size() && k < 5; ++k) s += (k ? ", " : "") + d.unread[k];
        v.warnings.push_back("읽지 못한 인클루드 " + std::to_string(d.unread.size()) + " 개 — " + s);
    }

    // ── 재료 ──────────────────────────────────────────────────────────────
    for (const auto& mat : list(m, "materials")) {
        const int mid = static_cast<int>(whole(mat, "mid"));
        const std::string now = materialSha(d, mid);
        if (now == text(mat, "card_sha256")) continue;
        block("material_changed", 1, "재질 " + std::to_string(mid) + (now.empty() ? " 의 카드가 덱에 없다" : " 의 카드가 초기응력을 만들 때와 다르다"));
    }
    {
        std::map<int, int> mids;
        for (const auto& file : d.files) for (const auto& p : part_cards::parts(file.lines, d.fw)) mids[p.pid] = p.mid;
        for (const auto* parts : {&stressParts, &refParts})
            for (const auto& [pid, p] : *parts) {
                const long long mid = whole(*p, "mid", -1);
                if (mid >= 0 && mids.count(pid) && mids[pid] != mid)
                    block("material_changed", 1, "파트 " + std::to_string(pid) + " 의 재질이 " + std::to_string(mid) + " 에서 " + std::to_string(mids[pid]) + " (으)로 바뀌었다");
            }
    }

    // ── 메시 — 요소 수가 다르면 견줄 요소가 다르다 ───────────────────────
    const json::Value* print = at(m, "mesh");
    if (print && counted) {
        if (meshPrint(mesh, eids).sha != text(*print, "sha256")) block("mesh_changed", 1, "초기응력을 가진 요소의 연결이나 좌표가 만들 때와 다르다(1e-6 mm)");
    } else if (print) {
        v.warnings.push_back("요소 수가 달라 메시 지문은 견주지 않았다");
    }

    // ── 설치 정보 ──────────────────────────────────────────────────────────
    if (!setinstallSha.empty()) {
        std::string was;
        for (const auto& in : list(m, "inputs")) if (text(in, "role") == "setinstall") was = text(in, "json_sha256");
        if (was.empty()) v.warnings.push_back("이력에 설치 정보가 없다 — 이 초기응력은 덱에서 잰 자리로 만들었다. 지금 설치 정보와 견주지 않았다");
        else if (was != setinstallSha) block("stale", 1, "설치 정보가 초기응력을 만든 뒤에 바뀌었다 — pressmap 을 다시 돌린다");
    }

    // ── 가정 ──────────────────────────────────────────────────────────────
    std::set<std::string> assumed;
    for (const auto& a : list(m, "assumptions")) assumed.insert(text(a, "field"));
    std::vector<int> silent;
    for (const auto& mat : list(m, "materials")) {
        const int mid = static_cast<int>(whole(mat, "mid"));
        const auto* ok = at(mat, "verified");
        const std::string key = "materials[" + std::to_string(mid) + "]";
        bool linear = false;
        for (const auto& l : list(mat, "laws")) linear = linear || at(l, "modulus_MPa");
        if ((!(ok && ok->b) && !assumed.count(key + ".verified")) || (linear && !assumed.count(key + ".law"))) silent.push_back(mid);
    }
    if (!silent.empty()) block("assumption_missing", silent.size(), "확인하지 못한 재질 · 직선으로 본 법칙인데 이력의 가정에 없다 — 재질 " + some(silent));

    // 이완한 상태를 옮긴 덱인데 판정을 통과한 기록이 없나 — 알리기만 한다
    if (text(m, "state") == "applied") {
        const json::Value* judge = at(m, "judge");
        const std::string verdict = judge ? text(*judge, "verdict") : std::string();
        if (verdict != "pass") v.warnings.push_back("이완 판정(relaxjudge)을 통과한 기록이 없는 상태를 옮긴 덱이다 — 판정 " + (verdict.empty() ? std::string("없음") : verdict));
    }

    // 낸 파일을 손으로 고쳤나 — 계약의 막는 목록에는 없어 알리기만 한다
    std::map<std::string, const DeckView::File*> byName;
    for (const auto& f : d.files) byName.emplace(f.name, &f);
    for (const auto& o : list(m, "outputs")) {
        const std::string want = text(o, "lines_sha256");
        const auto it = byName.find(text(o, "name"));
        if (want.empty() || it == byName.end() || text(o, "role") != "initial_stress") continue;
        if (cardSha(it->second->lines, d.fw) != want) v.warnings.push_back(it->first + " 의 글이 만들 때와 다르다 — 요소 수가 같아도 응력 값이 바뀌었을 수 있다");
    }
    return v;
}

bool openBundle(const std::string& path, Bundle& b, std::string& why) {
    namespace fs = std::filesystem;
    std::error_code ec;
    if (fs::is_directory(path, ec)) {
        for (const auto& f : fs::directory_iterator(path, ec))
            if (const auto x = f.path().extension(); f.is_regular_file(ec) && (x == ".json" || x == ".csv")) b.files[f.path().filename().string()] = readBytes(f.path().string());
        if (ec) { why = "폴더를 읽지 못했다: " + path; return false; }
    } else {
        std::map<std::string, std::string> all;
        if (!zipread::read(path, all, why)) return false;
        for (auto& [name, body] : all) {   // 묶음 안의 폴더 이름은 보지 않는다
            const size_t cut = name.find_last_of('/');
            if (!b.files.emplace(cut == std::string::npos ? name : name.substr(cut + 1), std::move(body)).second) { why = "묶음에 같은 이름의 파일이 둘 있다: " + name; return false; }
        }
    }
    const auto it = b.files.find("setinstall.json");
    if (it == b.files.end()) { why = "setinstall.json 이 없다: " + path; return false; }
    b.jsonSha = util::sha256Hex(it->second);
    std::string body = it->second, err;
    json::stripBom(body);
    if (!json::parse(body, b.root, err)) { why = "setinstall.json 을 읽지 못했다 — " + err; return false; }
    if (text(b.root, "schema") != "setinstall/1") { why = "setinstall/1 이 아니다: " + text(b.root, "schema"); return false; }
    return true;
}

}  // namespace prestress
}  // namespace KooRemapper
