// 누른 뒤 이완하는 세 명령이 함께 쓰는 도우미의 몸 — 설정 YAML 나무 · JSON 쓰기 · 이력 고치기 · 솔리드 초기응력 카드 걸음
#include "relax_kit.h"

#include "assembly/AssemblyConfigReader.h"   // parsePidValue — 파트 번호 값의 공용 규칙
#include "cli/ConsoleOutput.h"
#include "cli/Version.h"
#include "core/Mesh.h"
#include "core/Platform.h"
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"
#include "parser/MaterialIds.h"
#include "util/Sha256.h"
#include "util/YamlComment.h"
#include "util/YamlLogicalLines.h"
#include "util/YamlUnknownKey.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <sstream>

namespace KooRemapper {
namespace relaxkit {

using Lines = std::vector<std::string>;

// ── JSON ─────────────────────────────────────────────────────────────────────
Json jNull() { return Json(); }
Json jBool(bool b) { Json v; v.type = Json::Type::Bool; v.b = b; return v; }
Json jInt(long long i) { Json v; v.type = Json::Type::Int; v.i = i; return v; }
Json jReal(double d) { Json v; if (std::isfinite(d)) { v.type = Json::Type::Real; v.d = d; } return v; }
Json jText(const std::string& s) { Json v; v.type = Json::Type::String; v.s = s; return v; }
Json jArray() { Json v; v.type = Json::Type::Array; return v; }
Json jObject() { Json v; v.type = Json::Type::Object; return v; }
Json jList(const std::vector<int>& x) { Json v = jArray(); for (int i : x) v.arr.push_back(jInt(i)); return v; }

void put(Json& obj, const std::string& key, Json v) {
    for (auto& kv : obj.obj) if (kv.first == key) { kv.second = std::move(v); return; }
    obj.obj.emplace_back(key, std::move(v));
}

double number(const Json* v, double none) {
    if (!v) return none;
    return v->type == Json::Type::Int ? static_cast<double>(v->i) : v->type == Json::Type::Real ? v->d : none;
}

const Json* first(const Json* obj, std::initializer_list<const char*> keys) {
    if (obj && obj->type == Json::Type::Object)
        for (const char* k : keys)
            if (const Json* v = obj->get(k); v && !v->isNull()) return v;
    return nullptr;
}

namespace {

std::string realText(double d) {
    char buf[40];
    for (int p = 6; p <= 17; ++p) {
        std::snprintf(buf, sizeof(buf), "%.*g", p, d);
        if (std::strtod(buf, nullptr) == d) break;
    }
    const std::string s = buf;
    return s.find_first_of(".e") == std::string::npos ? s + ".0" : s;
}

bool leaf(const Json& v) { return v.type != Json::Type::Array && v.type != Json::Type::Object; }

void write(const Json& v, int depth, std::string& out) {
    const std::string pad(static_cast<size_t>(2 * (depth + 1)), ' '), close(static_cast<size_t>(2 * depth), ' ');
    switch (v.type) {
        case Json::Type::Null: out += "null"; return;
        case Json::Type::Bool: out += v.b ? "true" : "false"; return;
        case Json::Type::Int: out += std::to_string(v.i); return;
        case Json::Type::Real: out += realText(v.d); return;
        case Json::Type::String: out += json::quote(v.s); return;
        case Json::Type::Array: {
            const bool line = std::all_of(v.arr.begin(), v.arr.end(), leaf);
            out += "[";
            for (size_t i = 0; i < v.arr.size(); ++i) {
                out += line ? (i ? ", " : "") : (i ? ",\n" + pad : "\n" + pad);
                write(v.arr[i], depth + 1, out);
            }
            out += line ? "]" : "\n" + close + "]";
            return;
        }
        case Json::Type::Object:
            if (v.obj.empty()) { out += "{}"; return; }
            out += "{";
            for (size_t i = 0; i < v.obj.size(); ++i) {
                out += (i ? ",\n" : "\n") + pad + json::quote(v.obj[i].first) + ": ";
                write(v.obj[i].second, depth + 1, out);
            }
            out += "\n" + close + "}";
            return;
    }
}

// ── YAML ─────────────────────────────────────────────────────────────────────
struct Row { size_t indent = 0; std::string text; int line = 0; };

// 따옴표 · 괄호 밖의 「: 」 자리(줄 끝의 콜론도) — 없으면 npos
size_t colonOf(const std::string& s) {
    int deep = 0;
    char q = 0;
    for (size_t i = 0; i < s.size(); ++i) {
        const char c = s[i];
        if (q) { if (c == q) q = 0; continue; }
        if (c == '"' || c == '\'') q = c;
        else if (c == '[' || c == '{') ++deep;
        else if (c == ']' || c == '}') --deep;
        else if (c == ':' && deep == 0 && (i + 1 == s.size() || s[i + 1] == ' ')) return i;
    }
    return std::string::npos;
}

[[noreturn]] void bad(const std::string& why) { throw Stop(kBadInput, why); }

Json scalar(const std::string& raw) {
    const std::string t = yamlTrimEdges(raw);
    if (t.empty() || t == "null" || t == "~") return jNull();
    return jText(yamlDecodeQuotedScalar(t));
}

Json flow(const std::string& raw) {
    const std::string t = yamlTrimEdges(raw);
    if (t.empty() || (t[0] != '[' && t[0] != '{')) return scalar(t);
    const char want = t[0] == '[' ? ']' : '}';
    if (t.back() != want) bad(std::string("닫는 ") + want + " 가 없다: " + t);
    std::vector<std::string> items;
    int deep = 0;
    char q = 0;
    std::string cur;
    for (size_t i = 1; i + 1 < t.size(); ++i) {
        const char c = t[i];
        if (q) { if (c == q) q = 0; cur += c; continue; }
        if (c == '"' || c == '\'') q = c;
        if (c == '[' || c == '{') ++deep;
        if (c == ']' || c == '}') --deep;
        if (c == ',' && deep == 0) { items.push_back(cur); cur.clear(); continue; }
        cur += c;
    }
    if (!yamlTrimEdges(cur).empty()) items.push_back(cur);
    Json v = t[0] == '[' ? jArray() : jObject();
    for (const auto& it : items) {
        if (t[0] == '[') { v.arr.push_back(flow(it)); continue; }
        const std::string s = yamlTrimEdges(it);
        const size_t c = colonOf(s);
        if (c == std::string::npos) bad("「키: 값」 이 아니다: " + s);
        const std::string k = yamlDecodeQuotedScalar(yamlTrimEdges(s.substr(0, c)));
        if (v.get(k)) bad(k + " 를 두 번 적었다 — 하나만 적는다");
        v.obj.emplace_back(k, flow(s.substr(c + 1)));
    }
    return v;
}

Json tree(std::vector<Row>& r, size_t& i, size_t indent) {
    const bool list = r[i].text == "-" || r[i].text.rfind("- ", 0) == 0;
    Json v = list ? jArray() : jObject();
    while (i < r.size() && r[i].indent == indent) {
        Row& at = r[i];
        const bool dash = at.text == "-" || at.text.rfind("- ", 0) == 0;
        if (dash != list) break;                              // 표의 키 아래 같은 들여쓰기로 온 목록이 끝났다
        if (list) {
            const size_t skip = at.text.find_first_not_of(' ', 1);
            const std::string rest = skip == std::string::npos ? std::string() : at.text.substr(skip);
            if (rest == "-" || rest.rfind("- ", 0) == 0 || (!rest.empty() && rest[0] != '{' && rest[0] != '[' && colonOf(rest) != std::string::npos)) {
                at.indent += skip;                            // 「- - 1」 · 「- key: 값」 — 대시를 뗀 자리에서 한 단계 더
                at.text = rest;
                v.arr.push_back(tree(r, i, at.indent));
                continue;
            }
            v.arr.push_back(flow(rest));
            ++i;
            continue;
        }
        const size_t c = colonOf(at.text);
        if (c == std::string::npos) bad("「키: 값」 이 아닌 줄이다: " + at.text);
        const std::string k = yamlDecodeQuotedScalar(yamlTrimEdges(at.text.substr(0, c)));
        if (v.get(k)) bad(k + " 를 두 번 적었다 — 하나만 적는다");
        const std::string rest = yamlTrimEdges(at.text.substr(c + 1));
        ++i;
        if (!rest.empty()) { v.obj.emplace_back(k, flow(rest)); continue; }
        const bool under = i < r.size() && (r[i].indent > indent || (r[i].indent == indent && (r[i].text == "-" || r[i].text.rfind("- ", 0) == 0)));
        v.obj.emplace_back(k, under ? tree(r, i, r[i].indent) : jNull());
    }
    if (i < r.size() && r[i].indent > indent) bad("들여쓰기가 맞지 않는 줄이다: " + r[i].text);
    return v;
}

int ceilDiv(int a, int b) { return a <= 0 ? 0 : (a + b - 1) / b; }

}  // namespace

std::string dump(const Json& v) {
    std::string out;
    write(v, 0, out);
    return out + "\n";
}

void Conf::load(const std::string& tagName, const std::string& file) {
    tag = tagName;
    path = file;
    std::string tab;
    if (yamlScanTabIndent(file, tab)) bad(yamlTabIndentMessage(tag, tab));
    YamlIn f(file);
    if (!f.is_open()) bad(f.error().empty() ? "설정 파일을 열 수 없다: " + file : f.error());
    yamlSkipBOM(f);
    std::vector<Row> rows;
    int n = 0;
    for (std::string l; std::getline(f, l);) {
        ++n;
        if (!l.empty() && l.back() == '\r') l.pop_back();
        const std::string s = yamlStripComment(l), t = yamlTrimEdges(s);
        if (t.empty() || t[0] == '#' || t == "---") continue;
        rows.push_back({s.find_first_not_of(' '), t, n});
    }
    if (rows.empty()) bad("설정 파일이 비었다: " + file);
    size_t i = 0;
    root = tree(rows, i, rows[0].indent);
    if (i < rows.size()) bad("들여쓰기가 맞지 않는 줄이다: " + rows[i].text);
    if (root.type != Json::Type::Object) bad("설정 파일의 맨 위는 「키: 값」 이어야 한다");
}

const Json* Conf::at(const std::string& dotted) const {
    const Json* v = &root;
    std::istringstream in(dotted);
    for (std::string k; v && std::getline(in, k, '.');) v = v->type == Json::Type::Object ? v->get(k) : nullptr;
    return v && !v->isNull() ? v : nullptr;
}

void Conf::only(const std::string& where, std::initializer_list<const char*> keys) const {
    const Json* v = where.empty() ? &root : at(where);
    if (!v) return;
    if (v->type != Json::Type::Object) bad(where + " 는 「{키: 값, …}」 이어야 한다");
    const std::vector<std::string> known(keys.begin(), keys.end());
    for (const auto& kv : v->obj) {
        if (yamlKnownKey(kv.first, known)) continue;
        yamlRefusePidKey(tag, kv.first, known);
        const std::string near = yamlClosestKey(kv.first, known);
        bad("모르는 키 " + (where.empty() ? "" : where + ".") + kv.first + (near.empty() ? "" : " (비슷한 키: " + near + ")") + " — 값이 빠진 채 돌지 않도록 멈춘다");
    }
}

std::string Conf::text(const std::string& dotted, const std::string& none) const {
    const Json* v = at(dotted);
    if (!v) return none;
    if (v->type != Json::Type::String) bad(dotted + " 는 값 하나여야 한다");
    return v->s;
}

std::string Conf::file(const std::string& dotted) const {
    const std::string s = text(dotted);
    return s.empty() ? s : yamlResolvePath(deckscan::dirOf(path), s);
}

double Conf::real(const std::string& dotted, double none) const { return at(dotted) ? yamlReal(dotted, text(dotted)) : none; }
int Conf::integer(const std::string& dotted, int none) const { return at(dotted) ? yamlInt(dotted, text(dotted)) : none; }
bool Conf::flag(const std::string& dotted, bool none) const { return at(dotted) ? yamlBool(dotted, text(dotted), none) : none; }

std::vector<double> Conf::reals(const std::string& dotted) const {
    std::vector<double> out;
    const Json* v = at(dotted);
    if (!v) return out;
    const auto walk = [&](const Json& x, const auto& self) -> void {
        if (x.type == Json::Type::Array) { for (const auto& y : x.arr) self(y, self); return; }
        if (x.type != Json::Type::String) bad(dotted + " 는 수의 목록이어야 한다");
        out.push_back(yamlReal(dotted, x.s));
    };
    if (v->type != Json::Type::Array) bad(dotted + " 는 목록이어야 한다 — [a, b, c]");
    walk(*v, walk);
    return out;
}

std::set<int> Conf::ids(const std::string& dotted) const {
    std::set<int> out;
    const Json* v = at(dotted);
    if (!v) return out;
    std::string s;
    if (v->type == Json::Type::Array) {
        for (const auto& x : v->arr) {
            if (x.type != Json::Type::String) bad(dotted + " 는 파트 번호의 목록이어야 한다 — [20, 30-32]");
            s += (s.empty() ? "" : ", ") + x.s;
        }
        s = "[" + s + "]";
    } else s = text(dotted);
    bool all = false;
    try {
        AssemblyConfigReader::parsePidValue(s, [&](int p) { if (p == 0) all = true; else if (p > 0) out.insert(p); }, [&](int p) { out.insert(p); });
    } catch (const std::exception& e) { bad(dotted + " 값 '" + s + "' — " + e.what() + " — N · N-M · [N, …] 만 받는다"); }
    if (all) bad(dotted + " 에 all 은 받지 않는다 — 파트 번호를 적는다");
    return out;
}

// ── 이력 ─────────────────────────────────────────────────────────────────────
void Manifest::load(const std::string& tag, const std::string& file) {
    if (file.empty()) return;
    std::ifstream f(file, std::ios::binary);
    if (!f.is_open()) bad("이력(manifest)을 열 수 없다: " + file);
    std::stringstream buf;
    buf << f.rdbuf();
    std::string text = buf.str(), err;
    json::stripBom(text);
    if (!json::parse(text, root, err)) bad("이력(manifest)이 JSON 이 아니다: " + file + " — " + err);
    const Json* s = root.get("schema");
    if (!s || s->type != Json::Type::String || s->s.rfind("prestress.manifest/1", 0) != 0)
        bad("이력(manifest)의 schema 가 prestress.manifest/1 이 아니다: " + file + (s && s->type == Json::Type::String ? " — " + s->s : ""));
    path = file;
    given = true;
    (void)tag;
}

const Json* Manifest::part(int pid) const {
    const Json* p = given ? root.get("parts") : nullptr;
    if (p && p->type == Json::Type::Array)
        for (const auto& x : p->arr)
            if (static_cast<int>(number(first(&x, {"pid"}), 0)) == pid) return &x;
    return nullptr;
}

std::string Manifest::state() const {
    const Json* s = given ? root.get("state") : nullptr;
    return s && s->type == Json::Type::String ? s->s : std::string();
}

void Manifest::stamp(const std::string& op, const std::string& newState, const std::vector<std::pair<std::string, std::string>>& inputs) {
    if (!newState.empty()) put(root, "state", jText(newState));
    // 앞 명령과 그 산출은 history 로 옮긴다 — 어느 도구가 무엇을 냈는지 이어진다
    Json step = jObject();
    if (const Json* m = root.get("made_by")) put(step, "made_by", *m);
    if (const Json* o = root.get("outputs")) put(step, "outputs", *o);
    Json past = root.get("history") ? *root.get("history") : jArray();
    if (!step.obj.empty()) past.arr.push_back(step);
    Json by = jObject();
    put(by, "tool", jText(op));
    put(by, "version", jText(versionText()));
    put(root, "made_by", by);
    const Json* before = root.get("inputs");
    Json in = before && before->type == Json::Type::Array ? *before : jArray();
    in.arr.push_back(roleMark("manifest", path));
    for (const auto& p : inputs) if (!p.second.empty()) in.arr.push_back(roleMark(p.first, p.second));
    put(root, "inputs", in);
    put(root, "outputs", jArray());
    put(root, "history", past);
}

std::string manifestName(const std::string& outPath) {
    const size_t s = outPath.find_last_of("/\\"), d = outPath.rfind('.');
    return (d == std::string::npos || (s != std::string::npos && d < s) ? outPath : outPath.substr(0, d)) + ".prestress.json";
}

std::string shaOfFile(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f.is_open()) return std::string();
    std::stringstream buf;
    buf << f.rdbuf();
    return util::sha256Hex(buf.str());
}

Json roleMark(const std::string& role, const std::string& path) {
    Json v = jObject();
    put(v, "role", jText(role));
    for (const auto& kv : fileMark(path).obj) put(v, kv.first, kv.second);
    return v;
}

Json fileMark(const std::string& path) {
    Json v = jObject();
    put(v, "name", jText(Platform::getFilename(path)));
    const std::string sha = shaOfFile(path);
    put(v, "sha256", sha.empty() ? jNull() : jText(sha));
    return v;
}

std::string versionText() { return std::string("KooRemapper ") + kVersion + "+" + buildCommit(); }

Json meshPrint(const Mesh& mesh, const std::set<int>& eids) {
    long long elements = 0, count = 0;
    std::set<int> nodes;
    std::string text;
    for (int eid : eids) {
        const Element* e = mesh.getElement(eid);
        if (!e) continue;
        ++elements;
        text += "E " + std::to_string(eid);
        for (int n : mesh.cardNodes(*e)) { text += " " + std::to_string(n); if (n > 0) nodes.insert(n); }
        text += "\n";
    }
    const auto q = [](double v) { return std::to_string(std::llround(v * 1e6)); };
    for (int n : nodes) {
        const Node* a = mesh.getNode(n);
        if (!a) continue;
        ++count;
        text += "N " + std::to_string(n) + " " + q(a->position.x) + " " + q(a->position.y) + " " + q(a->position.z) + "\n";
    }
    Json v = jObject();
    put(v, "sha256", jText(util::sha256Hex(text)));
    put(v, "elements", jInt(elements));
    put(v, "nodes", jInt(count));
    put(v, "rounding_mm", jReal(1e-6));
    return v;
}

// ── 솔리드 초기응력 ──────────────────────────────────────────────────────────
std::vector<StressBlock> stressBlocks(const Lines& L, int deckFw, const std::string& what, std::vector<size_t>* sets) {
    std::vector<StressBlock> out;
    const size_t stop = deckscan::firstEndLine(L);
    for (size_t i = 0; i < stop;) {
        if (!deckscan::isKeywordLine(L[i])) { ++i; continue; }
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        size_t end = i + 1;
        while (end < stop && !deckscan::isKeywordLine(L[end])) ++end;
        if (kw == "*INITIAL_STRESS_SOLID_SET") { if (sets) sets->push_back(i); i = end; continue; }
        if (kw != "*INITIAL_STRESS_SOLID") { i = end; continue; }
        StressBlock b;
        b.kw = i;
        b.end = end;
        const int w = keywordFieldWidth(L[i], deckFw) >= 20 ? 20 : 10;
        std::vector<size_t> data;
        for (size_t j = i + 1; j < end; ++j) if (!cardcut::isCommentLine(L[j])) data.push_back(j);
        while (!data.empty() && cardcut::isBlank(L[data.back()])) data.pop_back();
        for (size_t m = 0; m < data.size();) {
            const auto c = cardcut::cut(L[data[m]], w);
            int f[8] = {0, 0, 0, 0, 0, 0, 0, 0};
            bool ok = true;
            for (size_t q = 0; q < 8 && q < c.f.size(); ++q) ok = ok && (c.f[q].empty() || (cards::toInt(c.f[q], f[q]) && f[q] >= 0));
            StressCard s;
            s.eid = f[0]; s.nint = f[1]; s.nhisv = f[2]; s.large = f[3]; s.iveflg = f[4]; s.nthint = f[6]; s.nthhsv = f[7];
            s.width = w;
            s.card = data[m];
            const long long n = s.large == 0 ? s.nint
                                             : static_cast<long long>(s.nint) * (2 + ceilDiv(s.nhisv - 3, 5)) + static_cast<long long>(s.nthint) * ceilDiv(s.nthhsv, 5);
            if (!ok || s.eid <= 0 || s.nint <= 0 || s.large > 1 || (s.large == 0 && (s.nhisv != 0 || s.nthint != 0)) || m + 1 + static_cast<size_t>(n) > data.size())
                throw Stop(kRefused, what + " 의 " + std::to_string(data[m] + 1) + " 째 줄(펼친 덱)에서 *INITIAL_STRESS_SOLID 카드를 읽지 못했다: " + L[data[m]]);
            for (long long k = 1; k <= n; ++k) s.data.push_back(data[m + static_cast<size_t>(k)]);
            m += 1 + static_cast<size_t>(n);
            b.cards.push_back(std::move(s));
        }
        out.push_back(std::move(b));
        i = end;
    }
    return out;
}

namespace {

// 적분점 k 의 응력 여섯이 놓인 (줄, 칸 차례) — LARGE 0 은 한 줄 여섯 칸, LARGE 1 은 다섯 칸 + 다음 줄 첫 칸
void placeOf(const StressCard& c, int k, int q, size_t& line, int& col, int& width) {
    if (c.large == 0) { line = c.data[static_cast<size_t>(k)]; col = q; width = c.width; return; }
    const size_t per = static_cast<size_t>(2 + ceilDiv(c.nhisv - 3, 5)), at = per * static_cast<size_t>(k);
    line = c.data[at + (q == 5 ? 1 : 0)];
    col = q == 5 ? 0 : q;
    width = c.width >= 20 ? 20 : 16;
}

}  // namespace

bool stressOf(const Lines& L, const StressCard& c, std::vector<std::array<double, 6>>& out) {
    out.assign(static_cast<size_t>(c.nint), {});
    for (int k = 0; k < c.nint; ++k)
        for (int q = 0; q < 6; ++q) {
            size_t line = 0;
            int col = 0, w = 0;
            placeOf(c, k, q, line, col, w);
            std::string cell;
            if (cards::commaCard(L[line])) {
                const auto f = deckscan::cardFields(L[line], w);
                if (static_cast<size_t>(col) < f.size()) cell = f[static_cast<size_t>(col)];
            } else if (const size_t from = static_cast<size_t>(col * w); from < L[line].size()) cell = cards::trim(L[line].substr(from, static_cast<size_t>(w)));
            double v = 0;
            if (!cell.empty() && !cards::wholeReal(cell, v)) return false;   // 빈 칸은 0 이다
            out[static_cast<size_t>(k)][static_cast<size_t>(q)] = v;
        }
    return true;
}

Lines withStress(const Lines& L, const StressCard& c, const std::vector<std::array<double, 6>>& s) {
    Lines out{L[c.card]};
    for (size_t d : c.data) out.push_back(L[d]);
    for (int k = 0; k < c.nint; ++k)
        for (int q = 0; q < 6; ++q) {
            size_t line = 0;
            int col = 0, w = 0;
            placeOf(c, k, q, line, col, w);
            size_t r = 1;
            while (c.data[r - 1] != line) ++r;
            char buf[40];
            const double v = s[static_cast<size_t>(k)][static_cast<size_t>(q)];
            std::snprintf(buf, sizeof(buf), w >= 16 ? "%16.9E" : "%10.3E", v);
            cardcut::setField(out[r], w, static_cast<size_t>(col), buf);
        }
    return out;
}

double cellVolume(const std::vector<std::array<double, 3>>& p) {
    const auto tet = [&](size_t a, size_t b, size_t c, size_t d) {
        double u[3], v[3], w[3];
        for (size_t k = 0; k < 3; ++k) { u[k] = p[b][k] - p[a][k]; v[k] = p[c][k] - p[a][k]; w[k] = p[d][k] - p[a][k]; }
        return (u[0] * (v[1] * w[2] - v[2] * w[1]) - u[1] * (v[0] * w[2] - v[2] * w[0]) + u[2] * (v[0] * w[1] - v[1] * w[0])) / 6.0;
    };
    if (p.size() < 8 || p.size() == 10) return p.size() < 4 ? 0.0 : tet(0, 1, 2, 3);
    return tet(0, 1, 2, 6) + tet(0, 2, 3, 6) + tet(0, 3, 7, 6) + tet(0, 7, 4, 6) + tet(0, 4, 5, 6) + tet(0, 5, 1, 6);
}

std::set<int> rigidMids(const Lines& L) {
    std::set<int> out;
    for (const auto& b : matids::scan(L).blocks) {
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[b.keyword]));
        if (kw.rfind("*MAT_RIGID", 0) == 0 || kw.rfind("*MAT_020", 0) == 0) for (const auto& s : b.sets) out.insert(s.mid);
    }
    return out;
}

Lines readLines(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f.is_open()) throw Stop(kBadInput, "파일을 열 수 없다: " + path);
    yamlSkipBOM(f);
    Lines out;
    for (std::string l; std::getline(f, l);) {
        if (!l.empty() && l.back() == '\r') l.pop_back();
        out.push_back(std::move(l));
    }
    return out;
}

std::string e16(double v) {
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%16.9E", v);
    return buf;
}

int run(const std::string& tag, ConsoleOutput& console, int (*body)(const std::string&, ConsoleOutput&), const std::string& yaml) {
    // 까닭은 stderr 로 낸다 — 플랫폼은 0 이 아닌 코드를 모두 실패로 보이고 그 까닭을 stderr 의 [ERROR] 줄에서 읽는다
    const auto stop = [&](int code, const std::vector<std::string>& why) {
        std::cout.flush();
        for (const auto& w : why) std::cerr << "[ERROR] [" << tag << "] " << w << "\n";
        return code;
    };
    try {
        return body(yaml, console);
    } catch (const Stop& s) {
        return stop(s.code, s.why);
    } catch (const YamlNumberError& e) {
        return stop(kBadInput, {e.what()});
    } catch (const std::exception& e) {
        return stop(kInternal, {std::string("내부 오류 — ") + e.what()});
    }
}

void say(ConsoleOutput& console, const std::vector<staged_write::Note>& notes, const std::string& tag) {
    for (const auto& n : notes) n.warn ? console.warning("[" + tag + "] " + n.text) : console.info("[" + tag + "] " + n.text);
}

}  // namespace relaxkit
}  // namespace KooRemapper
