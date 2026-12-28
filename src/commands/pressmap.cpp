// 자리마다 무른 층을 같은 압력으로 누르고 초기응력(−p n⊗n)이나 기준 형상을 적는다(2026-12-27).
//
// 차례 — 설정 → 덱(인클루드까지) · 설치 정보를 읽는다 → 다룰 수 있는 요소 · 재질인지 본다 → 푼다(pressmap_solve) → 절점 줄 · 기준 형상 스위치를 고친다 →
// 초기응력 파일 · 이력을 짓는다 → 관문(prestressgate)과 같은 검사로 스스로 본다 → 한꺼번에 바꿔 넣는다.
// 끝 코드가 0 이 아니면 덱을 남기지 않는다. 설정을 읽은 뒤의 거절은 보고(JSON)만 남긴다.
#include "commands/pressmap.h"

#include "cli/ConsoleOutput.h"
#include "cli/Version.h"
#include "commands/pressmap_solve.h"
#include "core/Platform.h"
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/DeckNewline.h"
#include "parser/DeckScan.h"
#include "parser/DeckWriter.h"
#include "parser/ElementCardLayout.h"
#include "parser/IncludeClosure.h"
#include "parser/InitialStressCard.h"
#include "parser/KFileReader.h"
#include "parser/MaterialIds.h"
#include "parser/OutputGuard.h"
#include "parser/PartCards.h"
#include "parser/Prestress.h"
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고
#include "util/Sha256.h"
#include "util/StagedWrite.h"
#include "util/Utf8.h"
#include "util/YamlTree.h"
#include "util/YamlUnknownKey.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <unordered_map>

using namespace KooRemapper;
using pressmap::Layer;
using pressmap::State;
using pressmap::Station;

namespace {

constexpr const char* kOp = "pressmap";
constexpr double kNoPressure = 1e-9;   // MPa — 이보다 작으면 눌리지 않은 요소로 본다
using Lines = std::vector<std::string>;
using json::Value;

std::string num(double v, const char* f = "%.9g") {
    char b[48];
    std::snprintf(b, sizeof(b), f, v == 0 ? 0.0 : v);
    return b;
}
std::string q(const std::string& s) { return json::quote(util::validUtf8(s)); }
std::string base(const std::string& p) { return Platform::getFilename(p); }
template <class T, class F> std::string joined(const T& v, F&& f, const char* sep = ", ") {
    std::string s;
    for (const auto& x : v) s += (s.empty() ? "" : sep) + f(x);
    return s;
}

// 멈춤 — code 가 비면 설정이 틀린 것(보고 없이 끝 코드 1)
struct Stop { int exit; std::string code, message; };
[[noreturn]] void bad(const std::string& m) { throw Stop{1, "", m}; }

struct Assumption { std::string field, used, why, effect; };
struct InputFile { std::string role, name, sha, jsonSha; };

struct Config {
    std::string model, output, setinstall;
    bool flatten = false;
    pressmap::Problem pr;
    std::map<std::string, std::set<int>> partMap;   // 묶음의 path 또는 key → PID
    std::map<int, std::set<std::string>> setUids;   // PID → 묶음이 적은 부품 번호
    std::vector<InputFile> curves;
};

// ── 설정 ─────────────────────────────────────────────────────────────────
const std::string& scalar(const std::string& key, const Value& v) {
    if (v.type != Value::Type::String) bad(key + " 는 값 하나여야 한다");
    return v.s;
}
double real(const std::string& key, const Value& v) { return yamlReal(key, scalar(key, v)); }
double positive(const std::string& key, const Value& v) {
    const double x = real(key, v);
    if (!(x > 0)) bad(key + " 는 0 보다 커야 한다: " + v.s);
    return x;
}
int pidOf(const std::string& key, const Value& v) {
    const int p = yamlInt(key, scalar(key, v));
    if (p <= 0) bad(key + " 는 파트 번호여야 한다: " + v.s);
    return p;
}
std::vector<int> pidList(const std::string& key, const Value& v) {
    if (v.type != Value::Type::Array) return {pidOf(key, v)};
    std::vector<int> out;
    for (const auto& x : v.arr) out.push_back(pidOf(key, x));
    if (out.empty()) bad(key + " 가 비었다");
    return out;
}
const std::vector<Value>& items(const std::string& key, const Value& v) {
    if (v.type != Value::Type::Array || v.arr.empty()) bad(key + " 는 목록이어야 한다");
    return v.arr;
}

Config readConfig(const std::string& yamlFile, ConsoleOutput& console) {
    Config c;
    const Value y = yamltree::read(yamlFile);
    const size_t cut = yamlFile.find_last_of("/\\");
    const std::string dir = cut == std::string::npos ? std::string() : yamlFile.substr(0, cut);
    // 구역 하나의 키를 훑는다 — 모르는 키는 경고, 빈 값은 안 준 것
    YamlKeyGuard topKeys("pressmap", {"model", "output", "drawn", "source", "setinstall", "part_map", "seats", "layers", "extra_gap_mm", "blend_mm", "limits", "flatten_includes"});
    YamlKeyGuard limitKeys("pressmap", {"max_pressure_MPa", "min_thickness_ratio", "min_jacobian"});
    YamlKeyGuard mapKeys("pressmap", {"part", "pid"});
    YamlKeyGuard layerKeys("pressmap", {"pid", "part_uid", "role", "law", "method", "free_thickness_mm"});
    YamlKeyGuard lawKeys("pressmap", {"modulus_MPa", "curve"});
    YamlKeyGuard seatKeys("pressmap", {"name", "hard", "order", "normal"});
    const auto each = [&](const Value& map, const std::string& where, YamlKeyGuard& guard, const auto& use) {
        if (map.type != Value::Type::Object) bad(where + " 는 키: 값 구역이어야 한다");
        for (const auto& [k, v] : map.obj) {
            if (k == "target_pid" || k == "target_pids") bad("이 명령은 " + k + " 를 쓰지 않는다 — 대상 파트는 layers[] 항목의 pid 에 적는다");
            if (const auto w = guard.check(k, where); !w.empty()) console.warning(w);
            if (yamlKnownKey(k, guard.known) && !v.isNull()) use(k, v);   // 경고는 키마다 한 번뿐이라 아는 키인지는 따로 본다
        }
    };

    std::string drawn, source;
    const Value *seats = nullptr, *layers = nullptr;
    pressmap::Problem& pr = c.pr;
    each(y, "", topKeys, [&](const std::string& k, const Value& v) {
        if (k == "model" || k == "output" || k == "setinstall") (k == "model" ? c.model : k == "output" ? c.output : c.setinstall) = yamlResolvePath(dir, scalar(k, v));
        else if (k == "drawn" || k == "source") (k == "drawn" ? drawn : source) = scalar(k, v);
        else if (k == "seats" || k == "layers") (k == "seats" ? seats : layers) = &v;
        else if (k == "extra_gap_mm" || k == "blend_mm") {
            const double x = real(k, v);
            if (x < 0) bad(k + " 는 0 이상이어야 한다: " + v.s);
            (k == "blend_mm" ? pr.blend : pr.extraGap) = x;
        } else if (k == "flatten_includes") c.flatten = yamlBool(k, scalar(k, v), false);
        else if (k == "limits") {
            each(v, "limits", limitKeys, [&](const std::string& l, const Value& x) {
                (l == "max_pressure_MPa" ? pr.limits.maxPressure : l == "min_thickness_ratio" ? pr.limits.minThicknessRatio : pr.limits.minJacobian) = positive("limits." + l, x);
            });
        } else {
            for (const auto& m : items(k, v)) {
                std::string part;
                std::set<int> pids;
                each(m, "part_map", mapKeys, [&](const std::string& l, const Value& x) {
                    if (l == "part") part = scalar("part_map.part", x);
                    else for (int p : pidList("part_map.pid", x)) pids.insert(p);
                });
                if (part.empty() || pids.empty()) bad("part_map 의 항목은 {part: <묶음의 path 나 key>, pid: N} 이다");
                c.partMap[part].insert(pids.begin(), pids.end());
            }
        }
    });
    if (c.model.empty()) bad("model: 이 필요하다");
    if (c.output.empty()) bad("output: 이 필요하다");
    if (drawn.empty()) bad("drawn: 이 필요하다 — 그려진 두께가 눌리지 않은 자유 두께면 free, 이미 끼운 두께면 installed. 겹침이 있다고 자유로 짐작하지 않는다");
    if (drawn != "free" && drawn != "installed") bad("drawn 은 free 또는 installed 여야 한다: " + drawn);
    if (!source.empty() && source != "deck" && source != "setinstall") bad("source 는 deck 또는 setinstall 이어야 한다: " + source);
    pr.installed = drawn == "installed";
    pr.fromColumns = source == "setinstall";
    if (pr.fromColumns && c.setinstall.empty()) bad("source: setinstall 이면 setinstall: 에 묶음(zip 이나 폴더)을 적는다");
    if (!c.partMap.empty() && c.setinstall.empty()) bad("part_map 은 setinstall 과 함께 쓴다");
    if (pr.limits.minThicknessRatio >= 1) bad("limits.min_thickness_ratio 는 1 보다 작아야 한다");
    if (pr.installed && pr.extraGap > 0) bad("extra_gap_mm 는 drawn: free 에서만 쓴다 — installed 는 그려진 자리가 곧 설치 형상이다");
    if (pr.installed && pr.blend > 0) bad("blend_mm 는 drawn: free 에서만 쓴다 — installed 는 덮이지 않은 곁이 이미 그려져 있다");
    if (!layers) bad("layers: 가 필요하다(층마다 {pid, law, method} 또는 {pid, role: thin})");
    if (!seats) bad("seats: 가 필요하다(자리마다 {name, hard: [아래, 위]})");

    std::map<int, size_t> layerAt;
    for (const auto& v : items("layers", *layers)) {
        Layer L;
        std::string role;
        bool law = false;
        each(v, "layers", layerKeys, [&](const std::string& k, const Value& x) {
            if (k == "pid") L.pid = pidOf("layers.pid", x);
            else if (k == "part_uid") L.partUid = scalar("layers.part_uid", x);
            else if (k == "role") role = scalar("layers.role", x);
            else if (k == "method") L.method = scalar("layers.method", x);
            else if (k == "free_thickness_mm") L.freeThickness = positive("layers.free_thickness_mm", x);
            else {
                law = true;
                std::string file;
                each(x, "layers.law", lawKeys, [&](const std::string& l, const Value& z) {
                    if (l == "modulus_MPa") L.law.modulus = positive("layers.law.modulus_MPa", z);
                    else file = yamlResolvePath(dir, scalar("layers.law.curve", z));
                });
                if (file.empty() == (L.law.modulus == 0)) bad("layers.law 는 modulus_MPa 와 curve 가운데 하나만 적는다");
                L.law.file = file;
            }
        });
        const std::string who = "layers 의 파트 " + std::to_string(L.pid);
        if (L.pid == 0) bad("layers 의 항목에 pid 가 없다");
        if (!layerAt.emplace(L.pid, pr.layers.size()).second) bad(who + " 를 두 번 적었다");
        if (!role.empty() && role != "thin" && role != "soft") bad(who + " 의 role 은 soft 또는 thin 이다: " + role);
        L.thin = role == "thin";
        if (L.thin && (law || !L.method.empty() || L.freeThickness > 0)) bad(who + " 는 thin 이라 두께가 그대로다 — law · method · free_thickness_mm 를 적지 않는다");
        if (!L.thin) {
            if (!law) bad(who + " 에 law 가 없다 — {modulus_MPa: E} 나 {curve: 파일}. 눌리지 않는 층이면 role: thin");
            if (L.method.empty()) L.method = "stress";
            if (L.method != "stress" && L.method != "refgeom") bad(who + " 의 method 는 stress 또는 refgeom 이다: " + L.method);
            if (pr.installed && L.freeThickness == 0) bad(who + " 에 free_thickness_mm 가 없다 — drawn: installed 이면 자유 두께를 적어야 얼마나 눌렸는지 안다");
            if (!pr.installed && L.freeThickness > 0) bad(who + " 의 free_thickness_mm 는 drawn: installed 에서만 쓴다 — free 면 그려진 두께가 자유 두께다");
        }
        pr.layers.push_back(std::move(L));
    }

    std::set<std::string> names;
    for (const auto& v : items("seats", *seats)) {
        pressmap::Seat s;
        std::vector<int> order;
        each(v, "seats", seatKeys, [&](const std::string& k, const Value& x) {
            if (k == "name") s.name = scalar("seats.name", x);
            else if (k == "hard") {
                if (items("seats.hard", x).size() != 2) bad("seats.hard 는 [아래, 위] 다 — 한쪽에 파트가 여럿이면 [[10, 11], [50]]");
                for (int p : pidList("seats.hard", x.arr[0])) s.below.insert(p);
                for (int p : pidList("seats.hard", x.arr[1])) s.above.insert(p);
            } else if (k == "order") order = pidList("seats.order", x);
            else if (x.type == Value::Type::String && x.s == "auto") return;
            else {
                if (x.type != Value::Type::Array || x.arr.size() != 3) bad("seats.normal 은 auto 또는 [nx, ny, nz] 다");
                const Vector3D n(real("seats.normal", x.arr[0]), real("seats.normal", x.arr[1]), real("seats.normal", x.arr[2]));
                if (!(n.magnitude() > 0)) bad("seats.normal 의 길이가 0 이다");
                s.hasNormal = true;
                s.normal = n.normalized();
            }
        });
        if (s.name.empty()) s.name = "seat" + std::to_string(pr.seats.size() + 1);
        if (!names.insert(s.name).second) bad("자리 이름이 겹친다: " + s.name);
        if (s.below.empty()) bad("자리 " + s.name + " 에 hard: [아래, 위] 가 없다");
        for (const auto* side : {&s.below, &s.above})
            for (int p : *side) if (layerAt.count(p)) bad("파트 " + std::to_string(p) + " 를 자리 " + s.name + " 의 hard 와 layers 에 함께 적었다");
        if (!s.hasNormal && std::any_of(s.below.begin(), s.below.end(), [&](int p) { return s.above.count(p) > 0; }))
            bad("자리 " + s.name + " 의 아래와 위에 같은 파트가 있다 — 어느 쪽이 아래인지 normal: [nx, ny, nz](아래 → 위)를 적는다");
        for (int p : order) {
            const auto it = layerAt.find(p);
            if (it == layerAt.end()) bad("자리 " + s.name + " 의 order 에 적은 파트 " + std::to_string(p) + " 가 layers 에 없다");
            if (std::find(s.order.begin(), s.order.end(), it->second) != s.order.end()) bad("자리 " + s.name + " 의 order 에 파트 " + std::to_string(p) + " 가 두 번 있다");
            s.order.push_back(it->second);
        }
        s.orderGiven = !order.empty();
        pr.seats.push_back(std::move(s));
    }
    return c;
}

// ── 압축 곡선 · 설치 정보 ────────────────────────────────────────────────
std::vector<std::string> cells(const std::string& line) {
    std::vector<std::string> out;
    std::stringstream s(line);
    for (std::string t; std::getline(s, t, ',');) out.push_back(yamlTrimEdges(t));
    return out;
}
Lines textLines(std::string body) {
    json::stripBom(body);
    Lines out;
    std::istringstream in(body);
    for (std::string l; std::getline(in, l);) {
        while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back();
        if (!l.empty()) out.push_back(l);
    }
    return out;
}

void readCurve(pressmap::Law& law) {
    const std::string body = prestress::readBytes(law.file), who = "압축 곡선 " + base(law.file);
    law.sha = util::sha256Hex(body);
    const Lines L = textLines(body);
    if (L.empty() || cells(L[0]) != std::vector<std::string>{"compressive_strain", "pressure_MPa"}) bad(who + " 의 머리글이 compressive_strain,pressure_MPa 가 아니다");
    for (size_t k = 1; k < L.size(); ++k) {
        const auto f = cells(L[k]);
        const std::string at = who + " " + std::to_string(k + 1) + "째 줄";
        if (f.size() != 2) bad(at + " 이 두 칸이 아니다: " + L[k]);
        const double e = yamlReal(at, f[0]), p = yamlReal(at, f[1]);
        if (k == 1 && (e != 0 || p != 0)) bad(who + " 의 첫 줄은 0,0 이어야 한다");
        if (k > 1 && (e <= law.strain.back() || p <= law.pressure.back())) bad(at + " — 두 칸 모두 앞 줄보다 커야 한다: " + L[k]);
        law.strain.push_back(e);
        law.pressure.push_back(p);
    }
    if (law.strain.size() < 2) bad(who + " 에 점이 둘 이상 있어야 한다");
}

const Value* at(const Value& v, const char* k) { return v.type == Value::Type::Object ? v.get(k) : nullptr; }
std::string text(const Value& v, const char* k) { const auto* p = at(v, k); return p && p->type == Value::Type::String ? p->s : std::string(); }
double number(const Value& v, const char* k) { const auto* p = at(v, k); return !p ? 0 : p->type == Value::Type::Int ? static_cast<double>(p->i) : p->type == Value::Type::Real ? p->d : 0; }
const std::vector<Value>& list(const Value& v, const char* k) {
    static const std::vector<Value> none;
    const auto* p = at(v, k);
    return p && p->type == Value::Type::Array ? p->arr : none;
}

// 묶음의 자리를 덱의 파트로 옮긴다
void readColumns(Config& c, const prestress::Bundle& b, std::vector<std::string>& warnings) {
    pressmap::Problem& pr = c.pr;
    struct Part { std::set<int> pids; std::string label; };
    std::map<std::string, Part> parts;
    std::set<std::string> used;
    const auto layerOf = [&](int pid) -> const Layer* { for (const auto& y : pr.layers) if (y.pid == pid) return &y; return nullptr; };
    for (const auto& p : list(b.root, "parts")) {
        const std::string key = text(p, "key"), path = text(p, "path");
        Part x;
        x.label = key + (path.empty() ? "" : "(" + path + ")");
        for (const auto& v : list(p, "deck_pids")) if (v.type == Value::Type::Int) x.pids.insert(static_cast<int>(v.i));
        for (const std::string& name : {path, key}) {
            const auto it = c.partMap.find(name);
            if (it == c.partMap.end() || name.empty() || used.count(name)) continue;
            x.pids = it->second;   // 사람이 적은 짝이 이긴다
            used.insert(name);
            break;
        }
        const std::string basis = text(p, "thickness_basis"), role = text(p, "role"), uid = text(p, "part_uid");
        for (int pid : x.pids) {
            if (!uid.empty()) c.setUids[pid].insert(uid);
            const Layer* y = layerOf(pid);
            if (!y) continue;
            if (!y->thin && (basis == "free" || basis == "installed") && (basis == "installed") != pr.installed)
                bad("두께 기준이 서로 다르다 — 설정의 drawn 은 " + std::string(pr.installed ? "installed" : "free") + ", 설치 정보의 " + x.label + " 는 " + basis);
            if ((role == "soft" && y->thin) || (role == "thin" && !y->thin) || role == "hard")
                warnings.push_back("파트 " + std::to_string(pid) + " 의 몫이 다르다 — layers 는 " + (y->thin ? "thin" : "soft") + ", 설치 정보의 " + x.label + " 는 " + role + ". 설정대로 했다");
        }
        parts[key] = std::move(x);
    }
    for (const auto& y : pr.layers) {
        const auto& have = c.setUids[y.pid];
        const std::string all = joined(have, [](const std::string& u) { return u; });
        if (!y.partUid.empty() && !have.empty() && !have.count(y.partUid)) warnings.push_back("파트 " + std::to_string(y.pid) + " 의 부품 번호가 다르다 — 설정은 " + y.partUid + ", 설치 정보는 " + all + ". 이력에 둘 다 적는다");
        if (y.partUid.empty() && have.size() > 1) warnings.push_back("파트 " + std::to_string(y.pid) + " 에 설치 정보의 부품 번호가 여럿이다(" + all + ") — 이력에 적지 않았다. layers 에 part_uid 로 고른다");
    }
    for (const auto& [name, pids] : c.partMap) if (!used.count(name)) bad("part_map 의 " + name + " 이 설치 정보의 parts 에 없다(path 나 key 를 그대로 적는다)");

    const Value* col = at(b.root, "columns");
    const std::string file = col ? text(*col, "file") : std::string();
    const auto body = b.files.find(file);
    if (file.empty() || body == b.files.end()) bad("설치 정보에 columns 파일이 없다: " + (file.empty() ? std::string("columns.csv") : file));
    if (const std::string want = text(*col, "sha256"), have = util::sha256Hex(body->second); want != have) bad("설치 정보의 " + file + " 지문이 다르다 — 적힌 것 " + want + ", 실제 " + have);
    pr.columnGrid = number(*col, "grid_mm");
    if (!(pr.columnGrid > 0)) bad("설치 정보의 columns.grid_mm 이 없다 — 어디까지를 덮인 것으로 볼지 알 수 없다");
    if (const auto* t = at(*col, "truncated"); t && t->b) warnings.push_back("설치 정보가 자리를 다 재지 못했다(truncated) — " + text(*col, "truncated_note"));
    for (const auto& u : list(b.root, "unresolved")) {
        std::string who;
        for (const auto& p : list(u, "parts")) who += (who.empty() ? "" : ", ") + (parts.count(p.s) ? parts[p.s].label : p.s);
        warnings.push_back("설치 정보에 풀리지 않은 자리가 있다 — " + text(u, "type") + " · " + who + " · 자리 " + num(number(u, "columns")) + " 개");
    }

    const Lines L = textLines(body->second);
    if (L.empty() || L[0] != "column,x,y,z,nx,ny,nz,layer,part,enter_mm,leave_mm") bad("설치 정보의 " + file + " 머리글이 column,x,y,z,nx,ny,nz,layer,part,enter_mm,leave_mm 이 아니다");
    std::map<std::string, std::pair<size_t, std::map<int, pressmap::Column::Row>>> at;   // 자리 → (색인, 층 차례)
    for (size_t k = 1; k < L.size(); ++k) {
        const auto f = cells(L[k]);
        const std::string line = file + " " + std::to_string(k + 1) + "째 줄";
        if (f.size() != 11) bad(line + " 이 열한 칸이 아니다: " + L[k]);
        double v[8];
        const size_t from[8] = {1, 2, 3, 4, 5, 6, 9, 10};
        for (size_t m = 0; m < 8; ++m) v[m] = yamlReal(line, f[from[m]]);
        const auto part = parts.find(f[8]);
        if (part == parts.end()) bad(line + " 의 part " + f[8] + " 가 parts 에 없다");
        auto [it, fresh] = at.try_emplace(f[0], pr.columns.size(), std::map<int, pressmap::Column::Row>());
        if (fresh) {
            const Vector3D n(v[3], v[4], v[5]);
            if (std::fabs(n.magnitude() - 1) > 1e-3) bad(line + " 의 법선이 단위 길이가 아니다");
            pr.columns.push_back({Vector3D(v[0], v[1], v[2]), n.normalized(), {}});
        }
        if (!it->second.second.emplace(yamlInt(line, f[7]), pressmap::Column::Row{part->second.pids, part->second.label, v[6], v[7]}).second) bad(line + " — 같은 자리에 layer 가 겹친다");
    }
    for (auto& [name, x] : at) for (auto& [layer, row] : x.second) pr.columns[x.first].rows.push_back(std::move(row));

    // 이을 수 없는 파트 — 짐작하지 않는다
    std::set<int> known;
    for (const auto& x : pr.columns) for (const auto& r : x.rows) known.insert(r.pids.begin(), r.pids.end());
    std::string lost;
    const auto need = [&](const std::set<int>& pids) {
        if (std::any_of(pids.begin(), pids.end(), [&](int p) { return known.count(p) > 0; })) return;
        for (int p : pids) lost += (lost.empty() ? "" : ", ") + std::to_string(p);
    };
    for (const auto& y : pr.layers) need({y.pid});
    for (const auto& s : pr.seats) { need(s.below); need(s.above); }
    if (lost.empty()) return;
    const std::string m = "설치 정보의 자리에 덱의 파트 " + lost + " 가 없다 — parts[].deck_pids 가 비었으면 part_map: - {part: \"<path>\", pid: N} 으로 잇는다";
    if (pr.fromColumns) bad(m);
    warnings.push_back(m + ". 자리 높이는 견주지 못한 데가 있다");
}

// ── 덱 ───────────────────────────────────────────────────────────────────
// 재질마다 기준 형상 스위치(REF)의 자리 — Vol_II R16 의 카드 표에서 확인한 것만. card 는 Card 1 부터 1, cell 은 0 부터
struct RefCell { const char* number; const char* name; int card; size_t cell; };
const RefCell kRef[] = {{"*MAT_005", "*MAT_SOIL_AND_FOAM", 2, 1}, {"*MAT_007", "*MAT_BLATZ-KO_RUBBER", 1, 3}, {"*MAT_027", "*MAT_MOONEY-RIVLIN_RUBBER", 1, 5},
                        {"*MAT_031", "*MAT_FRAZER_NASH_RUBBER_MODEL", 2, 7}, {"*MAT_038", "*MAT_BLATZ-KO_FOAM", 1, 3}, {"*MAT_057", "*MAT_LOW_DENSITY_FOAM", 2, 6},
                        {"*MAT_077_H", "*MAT_HYPERELASTIC_RUBBER", 1, 7}, {"*MAT_077_O", "*MAT_OGDEN_RUBBER", 1, 7}, {"*MAT_083", "*MAT_FU_CHANG_FOAM", 2, 6},
                        {"*MAT_179", "*MAT_LOW_DENSITY_SYNTHETIC_FOAM", 2, 6}, {"*MAT_181", "*MAT_SIMPLIFIED_RUBBER/FOAM", 1, 6}, {"*MAT_183", "*MAT_SIMPLIFIED_RUBBER_WITH_DAMAGE", 3, 1}};

int solverForm(const Mesh& mesh, int pid) {
    const auto it = mesh.partSolidElform.find(pid);
    return it == mesh.partSolidElform.end() ? 1 : it->second;
}

// REF 칸을 켠다 — 못 하면 Stop
void switchOnReference(Lines& L, int fw, int mid) {
    const std::string who = "재질 " + std::to_string(mid);
    const auto scan = matids::scan(L);
    const auto def = scan.defs.find(mid);
    if (def == scan.defs.end()) throw Stop{4, "material_in_include", who + " 의 카드가 주 덱에 없다 — 기준 형상 스위치(REF)를 켤 수 없다. flatten_includes: true 로 한 덱으로 펼친다"};
    const auto& b = scan.blocks[def->second.front().first];
    const auto& s = b.sets[def->second.front().second];
    std::string kw = deckscan::kwBare(deckscan::keywordToken(L[b.keyword]));
    if (kw.size() > 6 && kw.compare(kw.size() - 6, 6, "_TITLE") == 0) kw.resize(kw.size() - 6);
    const RefCell* cell = nullptr;
    for (const auto& r : kRef) if (kw == r.number || kw == r.name) cell = &r;
    if (!cell) throw Stop{4, "refgeom_material", who + "(" + kw + ") 의 기준 형상 스위치(REF) 자리를 모른다 — 이 재질은 method: stress 로 적는다"};
    int card = 1;
    size_t i = s.card1;
    while (card < cell->card && ++i < b.end) if (!cardcut::isCommentLine(L[i])) ++card;
    if (card < cell->card || i >= b.end || i > s.last) throw Stop{4, "refgeom_material", who + "(" + kw + ") 에 REF 가 있는 Card " + std::to_string(cell->card) + " 이 없다"};
    const int w = keywordFieldWidth(L[b.keyword], fw) >= 20 ? 20 : 10;
    const auto f = cardcut::cut(L[i], w).f;
    const std::string now = cell->cell < f.size() ? f[cell->cell] : std::string();
    if (now.find('&') != std::string::npos) throw Stop{4, "refgeom_material", who + "(" + kw + ") 의 REF 칸이 매개변수(" + now + ")다 — 수로 적는다"};
    if (std::fabs(std::strtod(now.c_str(), nullptr)) > 0) return;
    cardcut::setField(L[i], w, cell->cell, L[i].find('.') != std::string::npos ? "1.0" : "1");
}

// *NODE 줄의 좌표를 바꾼다 — 번호 · 구속 칸 · 주석은 그대로
void setNode(std::string& line, int w, const Vector3D& p) {
    std::string_view f[6];
    const auto as = deckscan::splitNodeLine(line, w, f);
    const size_t iw = static_cast<size_t>(w), rw = static_cast<size_t>(realFieldWidth(w));
    const std::string id(f[0]), tc(f[4]), rc(f[5]);
    // 줄 뒤의 글 — `$` 는 앞의 빈칸까지, 80 칸 뒤의 글은 그 칸에 그대로
    const size_t read = cards::cardLength(line, w);
    const bool memo = read < line.size() && line[read] != '$';
    const std::string note = read < line.size() ? line.substr(memo ? read : line.find_last_not_of(" \t", read - 1) + 1) : std::string();
    const double v[3] = {p.x, p.y, p.z};
    std::string out;
    if (as == deckscan::NodeLineAs::Comma || id.size() > iw || tc.size() > iw || rc.size() > iw) {
        out = id;
        for (double x : v) out += "," + yamlTrimEdges(prestress::field(x, 20));
        if (!tc.empty() || !rc.empty()) out += "," + tc + "," + rc;
    } else {
        const auto pad = [&](const std::string& s) { return std::string(iw - s.size(), ' ') + s; };
        out = pad(id);
        for (double x : v) out += prestress::field(x, static_cast<int>(rw));
        if (!tc.empty() || !rc.empty()) out += pad(tc) + pad(rc);
    }
    if (memo && out.size() < read) out.resize(read, ' ');
    line = out + note;
}
// 절점 줄마다 — use(줄 번호, NID, 칸 폭)
template <class F> void eachNode(const Lines& L, int fw, F&& use) {
    int w = 0;
    for (size_t i = 0; i < L.size(); ++i) {
        if (deckscan::isKeywordLine(L[i])) { w = deckscan::kwBare(deckscan::keywordToken(L[i])) == "*NODE" ? keywordFieldWidth(L[i], fw) : 0; continue; }
        if (w == 0 || L[i].empty() || L[i][0] == '$') continue;
        if (const int nid = deckscan::nodeLineId(L[i], w)) use(i, nid, w);
    }
}

struct Deck {
    Lines lines, tail;                 // 첫 *END 앞 · *END 와 그 뒤
    int fw = 8;
    prestress::DeckView view;          // 인클루드까지(첫 파일이 주 덱)
    Mesh mesh;
    std::map<int, int> midOf;
    std::map<int, int> nodeFile;       // 인클루드에 적힌 절점 → 그 파일의 색인
};

// 층마다 다룰 수 있는 것인지 · 셸의 두께 — 못 다루면 Stop
void inspect(Config& c, Deck& d, std::vector<std::string>& warnings) {
    pressmap::Problem& pr = c.pr;
    std::map<int, size_t> solids, shells, thick, second;
    for (const auto& [eid, e] : d.mesh.elements) {
        ++(e.type == ElementType::QUAD4 ? shells : solids)[e.partId];
        if (d.mesh.thickShellIds.count(eid)) ++thick[e.partId];
        if (d.mesh.allNodesOf(eid) || e.type == ElementType::TET10 || e.type == ElementType::HEX20) ++second[e.partId];
    }
    std::string none;
    const auto need = [&](int p) { if (!solids.count(p) && !shells.count(p)) none += (none.empty() ? "" : ", ") + std::to_string(p); };
    for (const auto& y : pr.layers) need(y.pid);
    for (const auto& s : pr.seats) for (const auto* side : {&s.below, &s.above}) for (int p : *side) need(p);
    if (!none.empty()) throw Stop{3, "no_part", "요소가 없는 파트다 — " + none + "(덱에 없거나 빔 · 질량뿐이다)"};

    const int esort = prestress::solidSort(d.view);
    std::set<int> layerPids;
    std::vector<std::string> unread;
    std::map<int, int> already;   // 이미 초기응력 · 기준 형상을 가진 요소
    for (auto& y : pr.layers) layerPids.insert(y.pid);
    for (const auto& s : prestress::stressCards(d.view, &unread))
        if (const Element* e = d.mesh.getElement(s.eid); e && layerPids.count(e->partId) && e->type != ElementType::QUAD4) ++already[e->partId];
    for (const auto& u : unread) warnings.push_back("이미 있는 초기응력 카드를 요소까지 읽지 못했다 — " + u + ". 이번에 적는 요소와 겹쳐도 알 수 없다");
    const auto refNodes = prestress::referenceNodes(d.view);
    for (auto& y : pr.layers) {
        const std::string who = "파트 " + std::to_string(y.pid);
        y.shell = shells.count(y.pid) > 0;
        if (y.shell && solids.count(y.pid)) throw Stop{4, "mixed_part", who + " 에 셸과 솔리드가 섞여 있다"};
        if (!y.thin && (y.shell || thick.count(y.pid)))
            throw Stop{4, "shell_soft", who + " 는 " + (y.shell ? "셸" : "두꺼운 셸") + " 파트라 무른 층으로 누를 수 없다 — 두께 방향 압축을 요소가 지지 못한다. 솔리드로 바꾸거나, 두께가 그대로인 층이면 role: thin"};
        if (second.count(y.pid)) throw Stop{4, "second_order", who + " 는 2차 요소라 다루지 못한다"};
        if (already.count(y.pid)) throw Stop{4, "already_prestressed", who + " 의 요소 " + std::to_string(already[y.pid]) + " 개에 이미 초기응력이 있다 — 두 번 적지 않는다"};
        if (!refNodes.empty()) {
            size_t n = 0;
            for (const auto& [eid, e] : d.mesh.elements) if (e.partId == y.pid) { bool any = false; d.mesh.forEachElementNode(e, [&](int k) { any = any || refNodes.count(k) > 0; }); n += any; }
            if (n) throw Stop{4, "already_refgeom", who + " 의 요소 " + std::to_string(n) + " 개에 이미 기준 형상(*INITIAL_FOAM_REFERENCE_GEOMETRY)이 있다"};
        }
        if (y.thin) continue;
        const int form = solverForm(d.mesh, y.pid);
        if (y.method == "refgeom" && form != 0 && form != 1 && form != 2 && form != 10 && form != 15)
            throw Stop{4, "refgeom_elform", who + " 의 ELFORM " + std::to_string(form) + " 은 기준 형상 카드를 받지 않는다(1 · 2 · 10 · 15 만 — Vol_I) — method: stress 로 적는다"};
        if (y.method != "stress") continue;
        for (const auto& [eid, e] : d.mesh.elements)
            if (e.partId == y.pid && prestress::solidPoints(d.mesh, e, esort) == 0)
                throw Stop{4, "unknown_elform", who + " 의 ELFORM " + std::to_string(form) + " 은 적분점 수를 확인하지 못했다 — 요소 " + std::to_string(eid)};
    }

    // 셸 두께 — 자리에 드는 셸(단단한 쪽 · 얇은 층)만 꼭 있어야 한다
    std::map<int, part_cards::ShellSection> secs;
    std::map<int, part_cards::Layered> layered;
    std::map<int, int> secOf;
    bool perElement = false;
    for (const auto& file : d.view.files) {
        for (const auto& [id, s] : part_cards::shellSections(file.lines)) secs[id] = s;
        for (const auto& [id, s] : part_cards::layeredParts(file.lines, d.fw)) layered[id] = s;
        for (const auto& p : part_cards::parts(file.lines, d.fw)) { secOf[p.pid] = p.secid; d.midOf[p.pid] = p.mid; }
        for (const auto& l : file.lines) {
            if (l.rfind("*", 0) != 0) continue;
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(l));
            perElement = perElement || (kw.rfind("*ELEMENT_SHELL", 0) == 0 && (kw.find("_THICKNESS") != std::string::npos || kw.find("_OFFSET") != std::string::npos));
        }
    }
    if (perElement && !shells.empty()) warnings.push_back("요소마다 적은 셸 두께 · 기준면(*ELEMENT_SHELL_THICKNESS · _OFFSET)은 보지 않았다 — 파트의 *SECTION_SHELL 두께로 재었다");
    std::set<int> inSeat;
    for (const auto& y : pr.layers) inSeat.insert(y.pid);
    for (const auto& s : pr.seats) { inSeat.insert(s.below.begin(), s.below.end()); inSeat.insert(s.above.begin(), s.above.end()); }
    for (const auto& [pid, n] : shells) {
        double t = 0, nloc = 0;
        bool tapered = false;
        if (const auto l = layered.find(pid); l != layered.end()) { for (const auto& p : l->second.plies) t += p.thick; nloc = l->second.nloc; }
        else if (const auto s = secs.find(secOf.count(pid) ? secOf[pid] : 0); s != secs.end()) { t = s->second.t; nloc = s->second.nloc; tapered = s->second.tapered; }
        if (inSeat.count(pid) && !(t > 0)) throw Stop{4, "shell_thickness", "셸 파트 " + std::to_string(pid) + " 의 두께를 읽지 못했다 — 자리 높이를 잴 수 없다"};
        if (inSeat.count(pid) && tapered) warnings.push_back("셸 파트 " + std::to_string(pid) + " 의 두께가 모서리마다 다르다 — 평균 " + num(t) + " 로 보았다");
        pr.shells[pid] = {0.5 * std::max(t, 0.0), -0.5 * nloc * std::max(t, 0.0)};
    }
}

// ── 초기응력 ─────────────────────────────────────────────────────────────
struct ElementStress { int eid; std::vector<std::array<double, 6>> points; };
struct LayerOut {
    size_t elements = 0;                          // 초기응력 카드를 적은 요소(refgeom 이면 파트의 요소)
    pressmap::Stats freeT, newT, pressure;
    double area = 0, force = 0;                   // 압력을 받는 아래 면
};

// 요소마다의 응력 — 절점의 압축률을 적분점으로 옮겨 법칙에서 압력을 읽는다
void stressOf(const Config& c, const Deck& d, const pressmap::Result& r, const std::map<int, Vector3D>& installedAt, std::vector<LayerOut>& out, std::vector<ElementStress>& cards) {
    const pressmap::Problem& pr = c.pr;
    const int esort = prestress::solidSort(d.view);
    std::vector<std::unordered_map<int, const Station*>> at(pr.layers.size());
    for (const auto& s : r.stations) for (int n : s.nodes) at[s.layer][n] = &s;
    const auto x = [&](int n) { const auto it = installedAt.find(n); return it != installedAt.end() ? it->second : d.mesh.getNode(n)->position; };
    out.assign(pr.layers.size(), {});
    for (size_t j = 0; j < pr.layers.size(); ++j) {
        const Layer& y = pr.layers[j];
        LayerOut& o = out[j];
        std::vector<double> free, now, press;
        for (const auto& s : r.stations) if (s.layer == j && s.state == State::Pressed) { free.push_back(s.freeT); now.push_back(s.newT); }
        o.freeT = pressmap::statsOf(free);
        o.newT = pressmap::statsOf(now);
        if (y.thin) continue;
        std::map<std::array<int, 4>, int> faces;
        std::vector<const Element*> elems;
        for (const auto& [eid, e] : d.mesh.elements) if (e.partId == y.pid) elems.push_back(&e);
        const auto key = [](std::vector<int> f) { std::sort(f.begin(), f.end()); std::array<int, 4> k{}; std::copy(f.begin(), f.end(), k.begin()); return k; };
        for (const Element* e : elems) for (const auto& f : pressmap::facesOf(*e)) ++faces[key(f)];
        for (const Element* e : elems) {
            auto n = d.mesh.cardNodes(*e);
            for (size_t k = 1; k < 8; ++k) if (n[k] <= 0) n[k] = n[k - 1];   // 사면체는 넷만 담는다 — 겹친 육면체로 본다
            const auto one = [&](const std::array<double, 8>& w) {   // 적분점 하나 — (압력, 법선)
                double e1 = 0, sum = 0;
                Vector3D dir;
                for (size_t k = 0; k < 8; ++k) {
                    const Station& s = *at[j].at(n[k]);
                    e1 += w[k] * s.strain;
                    sum += w[k];
                    dir += (s.normal.dot(at[j].at(n[0])->normal) < 0 ? -s.normal : s.normal) * w[k];
                }
                return std::make_pair(y.law.pressureAt(std::max(0.0, e1 / sum)), dir.normalized());
            };
            // 가운데 — 서로 다른 절점의 평균
            std::array<double, 8> mean{};
            for (size_t k = 0; k < 8; ++k) mean[k] = std::find(n.begin(), n.begin() + static_cast<std::ptrdiff_t>(k), n[k]) == n.begin() + static_cast<std::ptrdiff_t>(k) ? 1.0 : 0.0;
            const auto [p, normal] = one(mean);
            if (p > kNoPressure) press.push_back(p);
            for (const auto& f : pressmap::facesOf(*e)) {
                if (p <= kNoPressure || faces[key(f)] != 1) continue;
                std::vector<Vector3D> pts;
                double pe = 0;
                for (int nid : f) { pts.push_back(x(nid)); pe += at[j].at(nid)->strain; }
                const Vector3D a = pressmap::faceArea(pts);
                if (a.dot(normal) > -0.5 * a.magnitude()) continue;   // 아래 면만
                o.area += a.magnitude();
                o.force += y.law.pressureAt(pe / static_cast<double>(pts.size())) * std::fabs(a.dot(normal));
            }
            if (y.method != "stress") { ++o.elements; continue; }
            if (p <= kNoPressure) continue;
            ++o.elements;
            ElementStress s{e->id, {}};
            const int points = prestress::solidPoints(d.mesh, *e, esort);
            for (int g = 0; g < points; ++g) {
                std::array<double, 8> w = mean;
                if (points == 8) {   // 점 차례 — (−−−)(+−−)(++−)(−+−) 와 그 위 넷(Vol_I *INITIAL_STRESS_SOLID), 절점 차례와 같다
                    static const double sx[8] = {-1, 1, 1, -1, -1, 1, 1, -1}, sy[8] = {-1, -1, 1, 1, -1, -1, 1, 1}, sz[8] = {-1, -1, -1, -1, 1, 1, 1, 1};
                    const double a = 1 / std::sqrt(3.0);
                    const size_t gp = static_cast<size_t>(g);
                    for (size_t k = 0; k < 8; ++k) w[k] = (1 + a * sx[gp] * sx[k]) * (1 + a * sy[gp] * sy[k]) * (1 + a * sz[gp] * sz[k]) / 8;
                }
                const auto [pg, m] = one(w);
                s.points.push_back({-pg * m.x * m.x, -pg * m.y * m.y, -pg * m.z * m.z, -pg * m.x * m.y, -pg * m.y * m.z, -pg * m.z * m.x});   // 압축은 음수
            }
            cards.push_back(std::move(s));
        }
        o.pressure = pressmap::statsOf(press);
    }
    std::sort(cards.begin(), cards.end(), [](const auto& a, const auto& b) { return a.eid < b.eid; });
}

Lines prestressDeck(const std::vector<ElementStress>& cards, const std::vector<std::pair<int, Vector3D>>& refs, int fw) {
    Lines L = {fw == 20 ? "*KEYWORD LONG=Y" : fw == 10 ? "*KEYWORD I10=Y" : "*KEYWORD", "$ pressmap: 눌린 층의 초기 상태 — 압축이 음수다(-p n*n)"};
    if (!cards.empty()) {
        Lines s = {"*INITIAL_STRESS_SOLID", initial_stress::card1Comment(), "$#   sigxx     sigyy     sigzz     sigxy     sigyz     sigzx       eps"};
        for (const auto& e : cards) {
            s.push_back(initial_stress::card1(e.eid, static_cast<int>(e.points.size())));
            for (const auto& p : e.points) {
                std::string l;
                for (double v : p) l += prestress::field(v, 10);
                s.push_back(l + prestress::field(0.0, 10));
            }
        }
        widenGeneratedCards(s, fw);
        L.insert(L.end(), s.begin(), s.end());
    }
    if (!refs.empty()) {
        L.push_back("*INITIAL_FOAM_REFERENCE_GEOMETRY");
        const int rw = realFieldWidth(fw);
        for (const auto& [n, x] : refs) {
            const std::string id = std::to_string(n);
            L.push_back(std::string(static_cast<size_t>(fw) - id.size(), ' ') + id + prestress::field(x.x, rw) + prestress::field(x.y, rw) + prestress::field(x.z, rw));
        }
    }
    L.push_back("*END");
    return L;
}

// ── 보고 ─────────────────────────────────────────────────────────────────
std::string statsJson(const pressmap::Stats& s) { return s.n ? "{\"min\": " + num(s.lo) + ", \"p50\": " + num(s.mid) + ", \"max\": " + num(s.hi) + "}" : "null"; }
std::string assumptionsJson(const std::vector<Assumption>& a) {
    return "[" + joined(a, [](const Assumption& x) { return "\n    {\"field\": " + q(x.field) + ", \"used\": " + q(x.used) + ", \"why\": " + q(x.why) + ", \"effect\": " + q(x.effect) + "}"; }, ",") + (a.empty() ? "]" : "\n  ]");
}
const char* stateName(State s) { return s == State::Pressed ? "pressed" : s == State::Gap ? "gap" : s == State::Blended ? "blended" : "uncovered"; }

struct Output { std::string role, path, sha, linesSha; };

int run(const std::string& yamlFile, ConsoleOutput& console) {
    Config c = readConfig(yamlFile, console);
    pressmap::Problem& pr = c.pr;
    const bool dotK = c.output.size() > 2 && deckscan::upper(c.output.substr(c.output.size() - 2)) == ".K";
    const std::string stem = dotK ? c.output.substr(0, c.output.size() - 2) : c.output;
    const std::string outPath = dotK ? c.output : c.output + ".k", initPath = stem + "_prestress.k", freePath = stem + "_free.k", mapPath = stem + "_pressmap.csv",
                      reportPath = stem + "_pressmap.json", manifestPath = stem + ".prestress.json";
    {
        auto reads = output_guard::configAndModel(yamlFile, c.model);
        if (!c.setinstall.empty()) reads.push_back({c.setinstall, "setinstall"});
        for (const auto& y : pr.layers) if (!y.law.file.empty()) reads.push_back({y.law.file, "law.curve"});
        std::vector<std::string> writes = {outPath, initPath, mapPath, reportPath, manifestPath};
        if (pr.installed) writes.push_back(freePath);
        std::string why;
        if (output_guard::findClash(writes, reads, why)) bad(why);
    }

    std::vector<std::string> warnings;
    std::vector<Assumption> assumptions;
    std::vector<InputFile> inputs;
    std::vector<Output> outputs;
    std::vector<LayerOut> made;
    pressmap::Result r;
    std::vector<pressmap::Refusal> refusals;
    Deck d;
    staged_write::StagedFiles staged;
    std::string why;

    const auto report = [&](int code) {
        std::ostringstream j;
        const auto pids = [&](const std::set<int>& s) { return "[" + joined(s, [](int p) { return std::to_string(p); }) + "]"; };
        j << "{\n  \"format\": \"kooremapper.pressmap\",\n  \"version\": 1,\n  \"by\": " << q(std::string("KooRemapper ") + kVersion + "+" + buildCommit())
          << ",\n  \"ok\": " << (code == 0 ? "true" : "false") << ",\n  \"exit_code\": " << code << ",\n  \"model\": " << q(base(c.model)) << ",\n  \"output\": " << (code == 0 ? q(base(outPath)) : "null")
          << ",\n  \"drawn\": \"" << (pr.installed ? "installed" : "free") << "\",\n  \"source\": \"" << (pr.fromColumns ? "setinstall" : "deck") << "\""
          << ",\n  \"limits\": {\"max_pressure_MPa\": " << num(pr.limits.maxPressure) << ", \"min_thickness_ratio\": " << num(pr.limits.minThicknessRatio) << ", \"min_jacobian\": " << num(pr.limits.minJacobian) << "}"
          << ",\n  \"refusals\": [" << joined(refusals, [](const pressmap::Refusal& f) { return "\n    {\"code\": " + q(f.code) + ", \"count\": " + std::to_string(f.count) + ", \"message\": " + q(f.message) + "}"; }, ",") << (refusals.empty() ? "]" : "\n  ]");
        j << ",\n  \"seats\": [";
        for (size_t k = 0; k < r.seats.size(); ++k) {
            const auto& s = r.seats[k];
            j << (k ? "," : "") << "\n    {\"name\": " << q(pr.seats[k].name) << ", \"hard_below\": " << pids(pr.seats[k].below) << ", \"hard_above\": " << pids(pr.seats[k].above)
              << ", \"order\": [" << joined(pr.seats[k].order, [&](size_t y) { return std::to_string(pr.layers[y].pid); }) << "], \"order_from\": " << (s.orderFrom.empty() ? "null" : q(s.orderFrom))
              << ",\n     \"columns\": {\"pressed\": " << s.pressed << ", \"gap\": " << s.gap << ", \"uncovered\": " << s.uncovered << "}, \"seat_height_mm\": " << statsJson(s.height)
              << ", \"press_mm\": " << statsJson(s.press) << ", \"pressure_MPa\": " << statsJson(s.pressure)
              << ",\n     \"setinstall_height_difference_mm\": " << (s.difference.n ? "{\"columns\": " + std::to_string(s.difference.n) + ", \"p50\": " + num(s.difference.mid) + ", \"max\": " + num(s.difference.hi) + "}" : "null") << "}";
        }
        j << (r.seats.empty() ? "]" : "\n  ]") << ",\n  \"layers\": [";
        for (size_t k = 0; k < pr.layers.size(); ++k) {
            const Layer& y = pr.layers[k];
            const LayerOut o = k < made.size() ? made[k] : LayerOut();
            j << (k ? "," : "") << "\n    {\"pid\": " << y.pid << ", \"role\": \"" << (y.thin ? "thin" : "soft") << "\", \"method\": " << (y.thin ? "null" : q(y.method))
              << ", \"law\": " << (y.thin ? "null" : y.law.file.empty() ? "{\"modulus_MPa\": " + num(y.law.modulus) + "}" : "{\"curve\": " + q(base(y.law.file)) + ", \"sha256\": \"" + y.law.sha + "\"}")
              << ",\n     \"elements\": " << o.elements << ", \"free_thickness_mm\": " << statsJson(o.freeT) << ", \"pressed_thickness_mm\": " << statsJson(o.newT)
              << ",\n     \"compression\": " << (o.freeT.n ? num(1 - o.newT.mid / o.freeT.mid) : "null") << ", \"pressure_MPa\": " << statsJson(o.pressure)
              << ", \"area_mm2\": " << (y.thin ? "null" : num(o.area)) << ", \"normal_force_N\": " << (y.thin ? "null" : num(o.force)) << "}";
        }
        const bool solved = !r.seats.empty() && refusals.empty() && !pr.installed;
        j << "\n  ],\n  \"residual_overlap\": " << (solved ? "{\"max_mm\": " + num(r.residualOverlap) + ", \"columns_over_0.001mm\": " + std::to_string(r.residualCount) + "}" : "null")
          << ",\n  \"min_jacobian\": " << (solved && !r.moved.empty() ? "{\"value\": " + num(r.minJacobian) + ", \"element\": " + (r.minJacobianElement ? std::to_string(r.minJacobianElement) : "null") + "}" : "null")
          << ",\n  \"unlisted_parts\": [" << joined(r.unlisted, [](const auto& p) { return "{\"pid\": " + std::to_string(p.first) + ", \"columns\": " + std::to_string(p.second) + "}"; }) << "]"
          << ",\n  \"assumptions\": " << assumptionsJson(assumptions)
          << ",\n  \"outputs\": [" << joined(outputs, [](const Output& o) { return "{\"role\": " + q(o.role) + ", \"name\": " + q(base(o.path)) + "}"; }) << "]"
          << ",\n  \"warnings\": [" << joined(warnings, [](const std::string& w) { return q(w); }) << "]\n}\n";
        return j.str();
    };
    // 거절 — 덱을 남기지 않고 보고만 쓴다
    const auto refuse = [&](int code) {
        staged.discardAll();
        outputs.clear();
        for (const auto& w : warnings) console.warning(w);
        if (!staged.writeText(reportPath, report(code), why) || !staged.commit(reportPath, why)) console.warning("보고를 쓰지 못했다 — " + staged.unstage(why));
        else console.info("Report: " + reportPath);
        std::string left;
        std::error_code ec;
        for (const auto& p : {outPath, initPath, freePath, mapPath, manifestPath}) if (std::filesystem::exists(p, ec)) left += (left.empty() ? "" : ", ") + base(p);
        if (!left.empty()) console.warning("앞서 만든 산출이 남아 있다 — 이번 결과가 아니다: " + left);
        std::cout.flush();
        for (const auto& f : refusals) std::cerr << "[ERROR] [" << kOp << "] " << f.code << " — " << f.message << "\n";
        std::cerr << "[ERROR] [" << kOp << "] 거절했다 — 덱을 쓰지 않았다\n";
        return code;
    };

    // ── 1. 읽는다 ────────────────────────────────────────────────────────────
    include_closure::FlatDeck flat, solved;   // solved — 번호나 자리를 `&변수` · `<식>` 으로 적은 절점 · 요소를 값으로 적은 덱(2026-12-28 — 예전엔 그 절점을 옮기지 않았다 · rc 0)
    std::string model = c.model;
    prestress::Bundle bundle;
    try {
        if (c.flatten) {
            if (!flat.make(c.model, why)) bad("flatten_includes: " + why);
            if (flat.active()) { model = flat.path(); console.info("flatten_includes: 인클루드 " + std::to_string(flat.files()) + "개를 펼쳐 한 덱으로 낸다"); }
        }
        if (!solved.makeSolvedMesh(model, why)) warnings.push_back(why);
        if (solved.active()) model = solved.path();
        inputs.push_back({"deck", base(c.model), util::sha256Hex(prestress::readBytes(c.model)), ""});
        d.view = prestress::openDeck(model);
        std::istringstream in(prestress::readBytes(model));
        yamlSkipBOM(in);
        for (std::string l; std::getline(in, l);) { while (!l.empty() && l.back() == '\r') l.pop_back(); d.lines.push_back(std::move(l)); }
        const size_t end = std::min(d.lines.size(), deckscan::firstEndLine(d.lines));
        d.tail.assign(d.lines.begin() + static_cast<std::ptrdiff_t>(end), d.lines.end());
        d.lines.resize(end);
        d.fw = d.view.fw;
        if (!d.view.unread.empty()) bad("덱의 인클루드를 다 읽지 못했다 — " + d.view.unread.front() + (d.view.unread.size() > 1 ? " 등 " + std::to_string(d.view.unread.size()) + " 개" : "") + ". 그 안의 파트 · 초기응력을 볼 수 없다. 빠진 파일을 함께 주거나 한 덱으로 펼쳐 준다");
        for (const auto& f : include_closure::readScan(c.model, d.view.files.front().lines).files) inputs.push_back({"include", base(f.path), util::sha256Hex(prestress::readBytes(f.path)), ""});
        d.mesh = KFileReader().readFileWithIncludes(model);
        inputs.push_back({"config", base(yamlFile), util::sha256Hex(prestress::readBytes(yamlFile)), ""});
        for (auto& y : pr.layers)
            if (!y.law.file.empty()) { readCurve(y.law); inputs.push_back({"law", base(y.law.file), y.law.sha, ""}); }
        if (!c.setinstall.empty()) {
            if (!prestress::openBundle(c.setinstall, bundle, why)) bad("설치 정보를 읽지 못했다 — " + why);
            std::error_code ec;
            inputs.push_back({"setinstall", base(c.setinstall), std::filesystem::is_directory(c.setinstall, ec) ? bundle.jsonSha : util::sha256Hex(prestress::readBytes(c.setinstall)), bundle.jsonSha});
            readColumns(c, bundle, warnings);
        }
    } catch (const std::exception& e) { bad(e.what()); }
    if (d.view.files.size() > 1) {
        const auto folder = [](const std::string& p) { const std::string f = deckscan::dirOf(p); return f.empty() ? std::string(".") : f; };
        if (!include_closure::sameFile(folder(c.model), folder(outPath)))
            bad("덱에 *INCLUDE 가 있는데 산출을 다른 폴더(" + folder(outPath) + ")에 쓰면 그 이름이 어긋난다 — output 을 덱과 같은 폴더로 두거나 flatten_includes: true 로 한 덱으로 펼친다");
    }

    try {
        // ── 2. 다룰 수 있나 ──────────────────────────────────────────────────
        if (const std::string w = midorder::tet10OrderWarning(d.mesh); !w.empty()) warnings.push_back(w);
        inspect(c, d, warnings);
        std::map<int, std::vector<const Layer*>> byMid;
        for (const auto& y : pr.layers) if (!y.thin) byMid[d.midOf.count(y.pid) ? d.midOf[y.pid] : 0].push_back(&y);
        if (byMid.count(0)) throw Stop{4, "no_material", "파트 " + std::to_string(byMid[0].front()->pid) + " 의 재질을 찾지 못했다"};
        std::set<int> stressed;   // 층이 아니면서 이미 초기응력을 가진 파트
        for (const auto& s : prestress::stressCards(d.view)) if (const Element* e = d.mesh.getElement(s.eid)) stressed.insert(e->partId);
        for (const auto& [mid, ys] : byMid) {
            if (std::none_of(ys.begin(), ys.end(), [](const Layer* y) { return y->method == "refgeom"; })) continue;
            for (const Layer* y : ys) if (y->method == "stress") throw Stop{4, "shared_material", "재질 " + std::to_string(mid) + " 를 stress 층과 refgeom 층이 함께 쓴다 — 기준 형상 스위치를 켜면 stress 층의 초기응력이 무시된다. 재질을 나누거나 한 방법으로 맞춘다"};
            for (const auto& [pid, m] : d.midOf) {
                if (m != mid || std::any_of(ys.begin(), ys.end(), [&, p = pid](const Layer* y) { return y->pid == p; })) continue;
                if (stressed.count(pid)) throw Stop{4, "shared_material", "재질 " + std::to_string(mid) + " 를 초기응력이 있는 파트 " + std::to_string(pid) + " 도 쓴다 — 기준 형상 스위치를 켜면 그 초기응력이 무시된다. 재질을 나눈다"};
                warnings.push_back("재질 " + std::to_string(mid) + " 의 기준 형상 스위치를 켠다 — 파트 " + std::to_string(pid) + " 도 이 재질을 쓴다(기준 형상 줄이 없는 파트라 달라지지 않는다)");
            }
        }

        // ── 3. 푼다 ──────────────────────────────────────────────────────────
        pr.mesh = &d.mesh;
        r = pressmap::solve(pr);
        warnings.insert(warnings.end(), r.warnings.begin(), r.warnings.end());
        for (const auto& [pid, n] : r.unlisted) {
            warnings.push_back("자리 안에 적지 않은 파트 " + std::to_string(pid) + " 가 있다(줄 " + std::to_string(n) + " 개) — 그 두께를 빼고 셈했다. 눌리는 층이면 layers 에, 단단하면 hard 에 적는다");
            assumptions.push_back({"unlisted_parts[" + std::to_string(pid) + "]", "두께를 세지 않음", "자리 안에 있지만 layers 에도 hard 에도 없다", "그 두께만큼 압력을 작게 본다"});
        }
        if (!r.refusals.empty()) {
            refusals = r.refusals;
            int code = 4;
            for (const auto& f : refusals) if (f.exit != 4) code = f.exit;
            return refuse(code);
        }
        if (r.residualOverlap > 1e-3)
            warnings.push_back("누른 뒤에도 겹침이 남았다 — 최대 " + num(r.residualOverlap, "%.4g") + " mm(줄 " + std::to_string(r.residualCount) + " 개). 메시가 단단한 면의 굴곡보다 성기면 절점 사이가 겹친다");

        // ── 4. 덱 줄을 고친다 ────────────────────────────────────────────────
        for (size_t k = 1; k < d.view.files.size(); ++k) eachNode(d.view.files[k].lines, d.fw, [&](size_t, int nid, int) { d.nodeFile.emplace(nid, static_cast<int>(k)); });
        for (const auto& [nid, x] : r.moved)
            if (const auto it = d.nodeFile.find(nid); it != d.nodeFile.end())
                throw Stop{4, "node_in_include", "옮길 절점 " + std::to_string(nid) + " 가 인클루드 " + d.view.files[static_cast<size_t>(it->second)].name + " 에 있다 — flatten_includes: true 로 한 덱으로 펼친다"};
        Lines pressed = d.lines, freed;
        const auto move = [&](Lines& L) { eachNode(d.lines, d.fw, [&](size_t i, int nid, int w) { if (const auto it = r.moved.find(nid); it != r.moved.end()) setNode(L[i], w, it->second); }); };
        if (pr.installed) { freed = d.lines; move(freed); }
        else move(pressed);
        std::vector<std::pair<int, Vector3D>> refs;
        {
            std::map<int, Vector3D> at;
            std::set<int> mids;
            for (const auto& y : pr.layers) {
                if (y.method != "refgeom") continue;
                mids.insert(d.midOf[y.pid]);
                for (const auto& [eid, e] : d.mesh.elements)
                    if (e.partId == y.pid) d.mesh.forEachElementNode(e, [&](int n) {   // 자유 좌표 — free 면 그려진 자리, installed 면 부풀린 자리
                        const auto it = r.moved.find(n);
                        at[n] = pr.installed && it != r.moved.end() ? it->second : d.mesh.getNode(n)->position;
                    });
            }
            for (int m : mids) switchOnReference(pressed, d.fw, m);
            refs.assign(at.begin(), at.end());
        }

        // ── 5. 초기응력 · 이력 ───────────────────────────────────────────────
        std::vector<ElementStress> cards;
        stressOf(c, d, r, pr.installed ? std::map<int, Vector3D>() : r.moved, made, cards);
        if (std::none_of(r.stations.begin(), r.stations.end(), [](const Station& s) { return s.state == State::Pressed; }) || (cards.empty() && refs.empty())) throw Stop{3, "no_pressure", "눌린 자리가 없다 — 모든 자리에서 층의 두께가 자리 높이보다 작다(틈). 초기응력을 적을 요소가 없다"};
        const Lines init = prestressDeck(cards, refs, d.fw);
        pressed.push_back("$ pressmap: 눌린 층의 초기 상태");
        pressed.push_back("*INCLUDE");
        pressed.push_back(base(initPath));

        prestress::DeckView after = d.view;
        after.files.front().lines = pressed;
        after.files.push_back({base(initPath), Lines(init.begin(), init.end() - 1)});
        Mesh mesh = d.mesh;   // 쓴 글을 되읽은 좌표 — 관문이 볼 값
        eachNode(pressed, d.fw, [&](size_t i, int nid, int w) {
            double x[3];
            int n = 0;
            if (const auto it = mesh.nodes.find(nid); it != mesh.nodes.end() && deckscan::readNodeLine(pressed[i], w, n, x)) it->second.position = Vector3D(x[0], x[1], x[2]);
        });
        std::set<int> eids;
        for (const auto& s : cards) eids.insert(s.eid);
        for (const auto& y : pr.layers) if (y.method == "refgeom") for (const auto& [eid, e] : d.mesh.elements) if (e.partId == y.pid) eids.insert(eid);
        const auto print = prestress::meshPrint(mesh, eids);

        int fmatrx = 0;
        for (const auto& file : after.files)
            for (const auto& b : cardcut::blocks(file.lines))
                if (b.kw == "*CONTROL_SOLID" && !b.data.empty()) fmatrx = deckscan::fieldInt(cardcut::cut(file.lines[b.data[0]], keywordFieldWidth(file.lines[b.kwLine], d.fw) >= 20 ? 20 : 10).f, 1);
        if (fmatrx == 2 && !cards.empty()) warnings.push_back("덱의 *CONTROL_SOLID 가 FMATRX 2 다 — 고무 · 폼 가운데 여러 재질이 *INITIAL_STRESS_SOLID 를 무시한다(Vol_I). 그 재질은 method: refgeom 으로 적는다");
        for (const auto& [mid, ys] : byMid) {
            const std::string key = "materials[" + std::to_string(mid) + "]";
            for (const Layer* y : ys)
                if (y->law.file.empty()) { assumptions.push_back({key + ".law", "파트 " + std::to_string(y->pid) + " modulus_MPa " + num(y->law.modulus), "압축 곡선 대신 탄성계수를 받았다", "직선으로 봤다. 큰 압축에서 힘을 작게 본다"}); }
            assumptions.push_back({key + ".verified", "false", "솔버가 이 재질에 적힌 초기 상태를 어떻게 받는지, 설정의 압축 법칙이 재질 카드와 같은 힘을 내는지 확인하지 못했다", "해석의 첫 응력이 적은 값과 다를 수 있다"});
        }
        for (const auto& y : pr.layers) if (y.thin) assumptions.push_back({"layers[" + std::to_string(y.pid) + "].stress", "적지 않음", "두께가 그대로인 층이라 따라 움직이기만 한다", "그 층은 눌린 압력을 첫 걸음에 받는다"});

        std::ostringstream m;
        m << "{\n  \"schema\": \"prestress.manifest/1\",\n  \"state\": \"pressed\",\n  \"made_by\": {\"tool\": \"pressmap\", \"version\": " << q(std::string("KooRemapper ") + kVersion + "+" + buildCommit())
          << "},\n  \"inputs\": [" << joined(inputs, [](const InputFile& f) { return "\n    {\"role\": \"" + f.role + "\", \"name\": " + q(f.name) + ", \"sha256\": \"" + f.sha + "\"" + (f.jsonSha.empty() ? "" : ", \"json_sha256\": \"" + f.jsonSha + "\"") + "}"; }, ",")
          << "\n  ],\n  \"materials\": [" << joined(byMid, [&](const auto& x) {
                 return "\n    {\"mid\": " + std::to_string(x.first) + ", \"card_sha256\": \"" + prestress::materialSha(after, x.first) + "\", \"laws\": [" + joined(x.second, [](const Layer* y) {
                            return "{\"pid\": " + std::to_string(y->pid) + ", " + (y->law.file.empty() ? "\"modulus_MPa\": " + num(y->law.modulus) : "\"curve\": " + q(base(y->law.file)) + ", \"curve_sha256\": \"" + y->law.sha + "\"") + "}";
                        }) + "], \"verified\": false}";
             }, ",")
          << "\n  ],\n  \"parts\": [";
        bool first = true;
        size_t total = 0;
        for (size_t k = 0; k < pr.layers.size(); ++k) {
            const Layer& y = pr.layers[k];
            const LayerOut& o = made[k];
            if (y.thin || o.elements == 0) continue;
            // 부품 번호 — 설정의 것이 먼저, 없으면 설치 정보의 것. 둘이 다르면 둘 다 적는다
            const auto& have = c.setUids[y.pid];
            std::string uid = !y.partUid.empty() ? q(y.partUid) : have.size() == 1 ? q(*have.begin()) : "null";
            if (!y.partUid.empty() && !have.empty() && !have.count(y.partUid)) uid += ", \"setinstall_part_uid\": " + q(joined(have, [](const std::string& u) { return u; }));
            m << (first ? "" : ",") << "\n    {\"pid\": " << y.pid << ", \"part_uid\": " << uid << ", \"mid\": " << d.midOf[y.pid] << ", \"method\": \"" << y.method << "\", \"elements\": " << o.elements
              << ", \"free_thickness_mm\": " << (o.freeT.n ? num(o.freeT.mid) : "null") << ", \"pressed_thickness_mm\": " << (o.newT.n ? num(o.newT.mid) : "null") << ", \"relaxed_thickness_mm\": null"
              << ", \"pressure_MPa\": " << statsJson(o.pressure) << ", \"area_mm2\": " << num(o.area) << ", \"normal_force_N\": " << num(o.force) << "}";
            total += o.elements;
            first = false;
        }
        m << "\n  ],\n  \"mesh\": {\"sha256\": \"" << print.sha << "\", \"elements\": " << print.elements << ", \"nodes\": " << print.nodes << ", \"rounding_mm\": 1e-6},\n  \"outputs\": [";

        // ── 6. 쓴다 ──────────────────────────────────────────────────────────
        const auto newline = deck_newline::detect(c.model);
        const auto writeDeck = [&](const std::string& role, const std::string& path, const Lines& L, const Lines& tail) {
            std::string tmp;
            if (!staged.reserve(path, ".k", tmp, why)) bad("산출을 열 수 없다(" + path + ") — " + why);
            DeckWriter w(tmp, newline);
            for (const auto& l : L) w.stream() << l << "\n";
            for (const auto& l : tail) w.stream() << l << "\n";
            if (!w.close()) bad("산출을 쓰다 멈췄다: " + path);
            solved.restoreInto(tmp);
            outputs.push_back({role, path, util::sha256Hex(prestress::readBytes(tmp)), ""});
        };
        const Lines tail = d.tail.empty() ? Lines{"*END"} : d.tail;
        writeDeck(pr.installed ? "installed_deck" : "pressed_deck", outPath, pressed, tail);
        writeDeck("initial_stress", initPath, init, {});
        outputs.back().linesSha = prestress::cardSha(after.files.back().lines, after.fw);
        if (pr.installed) writeDeck("free_deck", freePath, freed, tail);
        std::string csv = "seat,pid,node_bottom,node_top,x,y,z,nx,ny,nz,state,free_mm,pressed_mm,compression,pressure_MPa,seat_height_mm,press_mm\n";
        for (const auto& s : r.stations) {
            const Vector3D p = s.base + s.dir * (0.5 * (s.lo + s.hi));
            csv += (s.seat < 0 ? std::string() : pr.seats[static_cast<size_t>(s.seat)].name) + "," + std::to_string(pr.layers[s.layer].pid) + "," + std::to_string(s.nodes.front()) + "," + std::to_string(s.nodes.back());
            for (double v : {p.x, p.y, p.z, s.normal.x, s.normal.y, s.normal.z}) csv += "," + num(v);
            csv += std::string(",") + stateName(s.state);
            if (s.state == State::Uncovered) { csv += ",,,,,,\n"; continue; }
            for (double v : {s.freeT, s.newT, s.strain, s.pressure}) csv += "," + num(v);
            csv += s.state == State::Blended ? ",,\n" : "," + num(s.height) + "," + num(s.press) + "\n";
        }
        const auto writeText = [&](const std::string& role, const std::string& path, const std::string& body) {
            if (!staged.writeText(path, body, why)) bad("산출을 쓰지 못했다(" + path + ") — " + staged.unstage(why));
            outputs.push_back({role, path, util::sha256Hex(body), ""});
        };
        writeText("map", mapPath, csv);
        m << joined(outputs, [](const Output& o) { return "\n    {\"role\": \"" + o.role + "\", \"name\": " + q(base(o.path)) + ", \"sha256\": \"" + o.sha + "\"" + (o.linesSha.empty() ? "" : ", \"lines_sha256\": \"" + o.linesSha + "\"") + "}"; }, ",")
          << "\n  ],\n  \"counts\": {\"written\": " << total << ", \"in_deck\": " << eids.size() << ", \"read_by_solver\": null},\n  \"assumptions\": " << assumptionsJson(assumptions) << ",\n  \"judge\": null\n}\n";

        // 스스로 검사 — 실행 앞의 관문과 같은 셈
        Value manifest;
        if (!json::parse(m.str(), manifest, why)) throw std::runtime_error("이력을 되읽지 못했다 — " + why);
        const auto verdict = prestress::check(after, mesh, manifest, bundle.jsonSha);
        if (!verdict.blocks.empty()) {
            for (const auto& b : verdict.blocks) refusals.push_back({"self_check." + b.code, b.detail, b.count, 5});
            return refuse(5);
        }
        writeText("manifest", manifestPath, m.str());
        if (!staged.writeText(reportPath, report(0), why)) bad("보고를 쓰지 못했다 — " + staged.unstage(why));
        for (const auto& o : outputs) if (!staged.commit(o.path, why)) bad("산출을 바꿔 넣지 못했다 — " + staged.unstage(why));
        if (!staged.commit(reportPath, why)) bad("보고를 바꿔 넣지 못했다 — " + staged.unstage(why));
        for (const auto& n : staged.takeNotes()) n.warn ? console.warning(n.text) : console.info(n.text);
    } catch (const Stop& e) {
        if (e.code.empty()) throw;
        refusals.push_back({e.code, e.message, 1, e.exit});
        return refuse(e.exit);
    }

    // ── 7. 콘솔 ──────────────────────────────────────────────────────────────
    for (size_t k = 0; k < r.seats.size(); ++k) {
        const auto& s = r.seats[k];
        console.info("자리 " + pr.seats[k].name + " — 높이 " + num(s.height.mid, "%.6g") + " mm · 눌림 " + num(s.press.mid, "%.6g") + " mm · 압력 " + num(s.pressure.mid, "%.6g") + " MPa(최대 " + num(s.pressure.hi, "%.6g") + ") · 눌린 줄 " +
                     std::to_string(s.pressed) + " · 틈 " + std::to_string(s.gap) + " · 안 덮임 " + std::to_string(s.uncovered) + (s.difference.n ? " · 설치 정보와 높이 차 최대 " + num(s.difference.hi, "%.4g") + " mm" : ""));
    }
    for (size_t k = 0; k < pr.layers.size(); ++k) {
        const LayerOut& o = made[k];
        if (!o.freeT.n) continue;
        console.info("  파트 " + std::to_string(pr.layers[k].pid) + "  " + num(o.freeT.mid, "%.6g") + " → " + num(o.newT.mid, "%.6g") + " mm" +
                     (pr.layers[k].thin ? "  (두께 그대로)" : "  압축 " + num(100 * (1 - o.newT.mid / o.freeT.mid), "%.4f") + " %  " + pr.layers[k].method + " 요소 " + std::to_string(o.elements) + "  힘 " + num(o.force, "%.6g") + " N"));
    }
    if (!pr.installed) console.info("  남은 겹침 최대 " + num(r.residualOverlap, "%.4g") + " mm · 가장 낮은 야코비안 " + num(r.minJacobian, "%.4g"));
    for (const auto& w : warnings) console.warning(w);
    console.success("Output: " + outPath);
    for (const auto& o : outputs) if (o.path != outPath) console.info("  " + o.path);
    console.info("Report: " + reportPath);
    return 0;
}

}  // namespace

int runPressMap(const std::string& yamlFile, ConsoleOutput& console) {
    const auto say = [&](const std::string& s) { std::cout.flush(); std::cerr << "[ERROR] [" << kOp << "] " << s << "\n"; };
    try {
        return run(yamlFile, console);
    } catch (const Stop& e) {
        say(e.message + " — 덱을 쓰지 않았다");
        return e.exit;
    } catch (const YamlNumberError& e) {
        say(e.what());
        return 1;
    } catch (const std::exception& e) {
        say(std::string("내부 오류 — ") + e.what());
        return 2;
    }
}
