// 이완 해석의 출력 폴더를 읽어 합격 · 불합격 · 판정 못 함을 정한다 — 수렴 숫자 하나로 정하지 않고, 출력이 모자라면 합격이라고 하지 않는다
//
// 읽는 것은 솔버가 글로 낸 파일뿐이다(이진 d3plot · binout 은 읽지 않는다). 꼴은 LS-DYNA R13 · R16.1 의 실제 출력과 맞췄다 — glstat · matsum · rcforc · nodout ·
// relax(이완 동안의 왜곡 운동에너지) · messag/mes0000/d3hsp 의 끝남 글. 이완이 수렴으로 끝났는지는 relax 의 마지막 줄을 허용값과 견줘 정한다.
#include "relaxjudge.h"

#include "cli/ConsoleOutput.h"
#include "commands/relax_kit.h"
#include "core/Platform.h"
#include "export/ExportModel.h"
#include "parser/CardFields.h"
#include "parser/DeckScan.h"
#include "parser/OutputGuard.h"
#include "util/StagedWrite.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <functional>
#include <map>
#include <set>
#include <sstream>

using namespace KooRemapper;
using namespace KooRemapper::relaxkit;
using Lines = std::vector<std::string>;
using V3 = std::array<double, 3>;
namespace fs = std::filesystem;

namespace {

constexpr const char* kOp = "relaxjudge";

struct Track { std::vector<double> t, v; };              // 시각과 값
struct Path3 { std::vector<double> t; std::vector<V3> v; };

struct Limits {
    double tail = 0.2, drift = 1e-3, force = 0.03, energy = 0.01, rise = 3.0, thickness = 0.01, pressure = 0.05;
};

struct Runs {                                            // 폴더에서 읽은 것
    std::vector<std::string> files;                      // 읽은 파일 이름
    bool binout = false;
    bool normal = false, error = false;
    std::string endText;                                 // 끝남을 말한 줄
    double pseudo = -1;                                  // 「initialization complete at · pseudo-time」
    double tol = -1, term = -1;                          // d3hsp 가 적은 이완의 허용값 · 끝 시각
    struct RelaxRow { double t, now, peak, factor, total; };
    std::vector<RelaxRow> relax;
    Track ke, ie;                                        // glstat
    std::map<int, Track> partKe, partRigid;              // matsum — 운동에너지 · 그 가운데 강체 이동 몫
    std::map<int, Path3> force;                          // rcforc — 접촉 번호마다
    std::map<int, Path3> disp;                           // nodout — 절점마다
};

double after(const std::string& l, const std::string& key, size_t from = 0) {
    const size_t p = l.find(key, from);
    double v = std::nan("");
    if (p != std::string::npos) {
        const size_t a = l.find_first_not_of(" \t", p + key.size());
        if (a != std::string::npos) cards::leadReal(l.data() + a, l.data() + std::min(l.find_first_of(" \t", a), l.size()), v);
    }
    return v;
}

double lastNumber(const std::string& l) {
    const std::string s = cards::trim(l);
    double v = std::nan("");
    size_t a = s.find_last_of(" \t");
    a = a == std::string::npos ? 0 : a + 1;
    if (!cards::leadReal(s.substr(a), v)) v = std::nan("");
    return v;
}

void eachLine(const fs::path& p, const std::function<void(const std::string&)>& f) {
    std::ifstream in(p, std::ios::binary);
    for (std::string l; std::getline(in, l);) { if (!l.empty() && l.back() == '\r') l.pop_back(); f(l); }
}

void readEnds(const fs::path& p, Runs& r) {
    bool init = false;
    eachLine(p, [&](const std::string& l) {
        if (l.find("N o r m a l    t e r m i n a t i o n") != std::string::npos) { r.normal = true; r.endText = "N o r m a l    t e r m i n a t i o n"; }
        if (l.find("E r r o r   t e r m i n a t i o n") != std::string::npos) { r.error = true; r.endText = cards::trim(l); }
        if (l.find("initialization complete at") != std::string::npos) init = true;
        if (init && l.find("pseudo-time") != std::string::npos) { r.pseudo = after(l, "="); init = false; }
        if (l.find("convergence tolerance for dynamic relaxation") != std::string::npos) r.tol = lastNumber(l);
        if (l.find("termination time for dynamic relaxation") != std::string::npos) r.term = lastNumber(l);
    });
}

void readRelax(const fs::path& p, Runs& r) {
    bool body = false;
    double t = 0;
    bool haveT = false;
    eachLine(p, [&](const std::string& l) {
        if (cards::trim(l) == "total ke") { body = true; return; }
        if (!body) return;
        std::istringstream in(l);
        std::vector<double> v;
        for (std::string s; in >> s;) { double x = 0; if (!cards::leadReal(s, x)) return; v.push_back(x); }
        if (v.size() == 1) { t = v[0]; haveT = true; }
        else if (v.size() == 4 && haveT) { r.relax.push_back({t, v[0], v[1], v[2], v[3]}); haveT = false; }
    });
}

void readGlstat(const fs::path& p, Runs& r) {
    double t = std::nan("");
    eachLine(p, [&](const std::string& l) {
        const size_t d = l.find("..");
        if (d == std::string::npos) return;
        const std::string name = cards::trim(l.substr(0, d));
        const double v = lastNumber(l);
        if (name == "time") t = v;
        else if (std::isfinite(t) && std::isfinite(v)) {
            if (name == "kinetic energy") { r.ke.t.push_back(t); r.ke.v.push_back(v); }
            else if (name == "internal energy") { r.ie.t.push_back(t); r.ie.v.push_back(v); }
        }
    });
}

void readMatsum(const fs::path& p, Runs& r) {
    double t = std::nan("");
    int mat = 0;
    double mom[3] = {0, 0, 0};
    eachLine(p, [&](const std::string& l) {
        const std::string s = cards::trim(l);
        if (s.rfind("time =", 0) == 0) { t = after(l, "="); return; }
        if (s.rfind("mat.#=", 0) == 0) {
            mat = static_cast<int>(after(l, "mat.#="));
            const double k = after(l, "kinen=");
            if (std::isfinite(t) && std::isfinite(k)) { r.partKe[mat].t.push_back(t); r.partKe[mat].v.push_back(k); }
        } else if (s.rfind("x-mom=", 0) == 0) { mom[0] = after(l, "x-mom="); mom[1] = after(l, "y-mom="); mom[2] = after(l, "z-mom="); }
        else if (s.rfind("x-rbv=", 0) == 0 && mat > 0) {
            const double e = 0.5 * (mom[0] * after(l, "x-rbv=") + mom[1] * after(l, "y-rbv=") + mom[2] * after(l, "z-rbv="));
            if (std::isfinite(t) && std::isfinite(e)) { r.partRigid[mat].t.push_back(t); r.partRigid[mat].v.push_back(e); }
        }
    });
}

void readRcforc(const fs::path& p, Runs& r) {
    eachLine(p, [&](const std::string& l) {
        std::istringstream in(l);
        std::string who, id;
        in >> who >> id;
        who = cards::upper(who);
        int cid = 0;
        if ((who != "SURFA" && who != "SLAVE") || !cards::toInt(id, cid)) return;   // slave — R11 이전의 이름(견본 없이 공개 문서로)
        const size_t at = l.find(" time ");
        if (at == std::string::npos) return;
        const double t = after(l, " time "), x = after(l, " x ", at), y = after(l, " y ", at), z = after(l, " z ", at);
        if (!std::isfinite(t) || !std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z)) return;
        r.force[cid].t.push_back(t);
        r.force[cid].v.push_back({{x, y, z}});
    });
}

void readNodout(const fs::path& p, Runs& r) {
    double t = std::nan("");
    bool disp = false;
    eachLine(p, [&](const std::string& l) {
        if (l.find("( at time") != std::string::npos) { t = after(l, "( at time"); disp = false; return; }
        if (l.find("nodal point") != std::string::npos) { disp = l.find("x-disp") != std::string::npos; return; }   // 회전 블록(x-rot)은 넘긴다
        if (!disp || !std::isfinite(t) || cards::trim(l).empty()) return;
        const size_t len = l.find_last_not_of(" \t") + 1;
        if (len < 37) return;
        // 번호 + 값 열둘(칸 폭 12) — 붙은 숫자도 읽게 오른쪽에서 칸을 자른다. 열둘이 아니면 앞의 셋만 있는 꼴로 보지 않고 버린다
        if (len <= 144) return;
        const size_t idw = len - 144;
        int id = 0;
        V3 u{};
        if (!cards::toInt(cards::trim(l.substr(0, idw)), id) || id <= 0) return;
        for (size_t k = 0; k < 3; ++k) if (!cards::wholeReal(l.substr(idw + 12 * k, 12), u[k])) return;
        r.disp[id].t.push_back(t);
        r.disp[id].v.push_back(u);
    });
}

struct Span { size_t a = 0, b = 0; bool any() const { return b > a; } };   // [a, b)
struct Phases { Span relax, follow; };

// 시각이 되돌아간 자리(이완 뒤 0 으로) 또는 이완 끝 시각을 지난 자리에서 나눈다. drEnd < 0 이면 이완 단계가 없는 풀이(암시적) — 전부 relax
Phases split(const std::vector<double>& t, double drEnd, double follow) {
    Phases p;
    const size_t n = t.size();
    if (drEnd < 0) { p.relax = {0, n}; return p; }
    size_t cut = 0;
    for (size_t i = 1; i < n && !cut; ++i) if (t[i] < t[i - 1]) cut = i;
    if (!cut && n && t.back() > drEnd * 1.000001 && t.front() < drEnd && !(follow > 0 && std::fabs(t.back() - follow) < 0.05 * follow))
        while (cut < n && t[cut] <= drEnd * 1.000001) ++cut;
    if (cut) { p.relax = {0, cut}; p.follow = {cut, n}; return p; }
    if (n && std::fabs(t.back() - drEnd) <= 0.05 * drEnd && !(follow > 0 && std::fabs(t.back() - follow) < std::fabs(t.back() - drEnd))) p.relax = {0, n};
    else p.follow = {0, n};
    return p;
}

// 구간의 마지막 몫 — 상태가 셋보다 적으면 빈 구간
Span tailOf(const std::vector<double>& t, Span s, double part) {
    if (!s.any()) return {};
    const double from = t[s.b - 1] - part * (t[s.b - 1] - t[s.a]) * (1 + 1e-9);
    Span r{s.b, s.b};
    while (r.a > s.a && t[r.a - 1] >= from) --r.a;
    return r.b - r.a >= 3 ? r : Span{};
}

struct Check {
    std::string name, status;                             // pass · fail · unknown · not_applicable
    double value = std::nan(""), limit = std::nan("");
    std::string basis, detail;
};

double norm(const V3& a) { return std::sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]); }

// 부품의 두께(중앙값) — 육면체를 두께 방향(부품 상자의 가장 얇은 축)으로 겉에서 겉까지 이어 잰다.
// 육면체가 아닌 요소가 있으면 재지 못한다(NaN 과 까닭)
double thicknessOf(const solver_export::Model& m, int pid, std::string& why) {
    std::vector<const solver_export::Elem*> es;
    V3 lo{{1e300, 1e300, 1e300}}, hi{{-1e300, -1e300, -1e300}};
    for (const auto& e : m.elems) {
        if (e.pid != pid) continue;
        if (e.family != solver_export::Family::Solid || e.shape != solver_export::Shape::Hex8) { why = "육면체가 아닌 요소가 있다"; return std::nan(""); }
        es.push_back(&e);
        for (int k = 0; k < 8; ++k) {
            const auto* n = m.node(m.nodesOf(e)[k]);
            if (!n) { why = "절점이 없는 요소가 있다"; return std::nan(""); }
            const double x[3] = {n->x, n->y, n->z};
            for (size_t q = 0; q < 3; ++q) { lo[q] = std::min(lo[q], x[q]); hi[q] = std::max(hi[q], x[q]); }
        }
    }
    if (es.empty()) { why = "dynain 에 그 부품의 요소가 없다"; return std::nan(""); }
    size_t ax = 0;
    for (size_t q = 1; q < 3; ++q) if (hi[q] - lo[q] < hi[ax] - lo[ax]) ax = q;
    static const int F[6][4] = {{0, 1, 2, 3}, {4, 5, 6, 7}, {0, 1, 5, 4}, {3, 2, 6, 7}, {0, 3, 7, 4}, {1, 2, 6, 5}};   // 마주 보는 짝이 이웃해 있다(0-1 · 2-3 · 4-5)
    const auto mid = [&](const int* c, int f) {
        V3 p{};
        for (int k = 0; k < 4; ++k) { const auto* n = m.node(c[F[f][k]]); p[0] += n->x / 4; p[1] += n->y / 4; p[2] += n->z / 4; }
        return p;
    };
    const auto key = [&](const int* c, int f) { std::array<int, 4> a{{c[F[f][0]], c[F[f][1]], c[F[f][2]], c[F[f][3]]}}; std::sort(a.begin(), a.end()); return a; };
    std::map<std::array<int, 4>, std::vector<size_t>> at;
    std::vector<int> down(es.size());                      // 두께 방향으로 아래를 보는 면(마주 보는 면은 ^1)
    for (size_t i = 0; i < es.size(); ++i) {
        const int* c = m.nodesOf(*es[i]);
        double best = -1;
        for (int a = 0; a < 3; ++a) {
            const V3 p = mid(c, 2 * a), q = mid(c, 2 * a + 1);
            const V3 d{{q[0] - p[0], q[1] - p[1], q[2] - p[2]}};
            const double al = norm(d) > 0 ? std::fabs(d[ax]) / norm(d) : 0;
            if (al > best) { best = al; down[i] = d[ax] > 0 ? 2 * a : 2 * a + 1; }
        }
        at[key(c, down[i])].push_back(i);
    }
    std::vector<double> t;
    std::map<std::array<int, 4>, size_t> tops;
    for (size_t i = 0; i < es.size(); ++i) tops[key(m.nodesOf(*es[i]), down[i] ^ 1)] = i;
    for (size_t i = 0; i < es.size(); ++i) {
        const int* c = m.nodesOf(*es[i]);
        if (tops.count(key(c, down[i]))) continue;
        const V3 start = mid(c, down[i]);
        size_t j = i;
        for (size_t guard = 0; guard < es.size(); ++guard) {
            const auto up = at.find(key(m.nodesOf(*es[j]), down[j] ^ 1));
            if (up == at.end()) break;
            j = up->second.front();
        }
        const V3 end = mid(m.nodesOf(*es[j]), down[j] ^ 1);
        t.push_back(norm({{end[0] - start[0], end[1] - start[1], end[2] - start[2]}}));
    }
    if (t.empty()) { why = "두께 방향으로 이어지는 요소를 찾지 못했다"; return std::nan(""); }
    std::sort(t.begin(), t.end());
    return t.size() % 2 ? t[t.size() / 2] : 0.5 * (t[t.size() / 2 - 1] + t[t.size() / 2]);
}

int body(const std::string& yaml, ConsoleOutput& console) {
    Conf c;
    c.load(kOp, yaml);
    c.only("", {"results", "bundle", "manifest", "limits", "output"});
    c.only("limits", {"tail", "drift", "force_change", "energy_ratio", "energy_rise", "thickness", "pressure"});
    const std::string dir = c.file("results"), bundleFile = c.file("bundle");
    if (dir.empty()) throw Stop(kBadInput, "results: 가 필요하다 — 이완 해석의 출력 폴더");
    std::error_code ec;
    if (!fs::is_directory(dir, ec)) throw Stop(kBadInput, "results 폴더가 없다: " + dir);
    Limits lim;
    lim.tail = c.real("limits.tail", lim.tail);
    lim.drift = c.real("limits.drift", lim.drift);
    lim.force = c.real("limits.force_change", lim.force);
    lim.energy = c.real("limits.energy_ratio", lim.energy);
    lim.rise = c.real("limits.energy_rise", lim.rise);
    lim.thickness = c.real("limits.thickness", lim.thickness);
    lim.pressure = c.real("limits.pressure", lim.pressure);
    if (!(lim.tail > 0 && lim.tail < 1)) throw Stop(kBadInput, "limits.tail 은 0 과 1 사이여야 한다(마지막 몇 할을 볼지)");
    for (double v : {lim.drift, lim.force, lim.energy, lim.rise, lim.thickness, lim.pressure}) if (!(v > 0)) throw Stop(kBadInput, "limits 의 값은 0 보다 커야 한다");
    std::string out = c.file("output");
    if (out.empty()) out = deckscan::joinPath(deckscan::dirOf(yaml), "relaxjudge.json");
    Manifest man;
    man.load(kOp, c.file("manifest"));

    Json bundle;
    if (!bundleFile.empty()) {
        std::ifstream f(bundleFile, std::ios::binary);
        std::stringstream buf;
        buf << f.rdbuf();
        std::string err;
        if (!f.is_open() || !json::parse(buf.str(), bundle, err)) throw Stop(kBadInput, "bundle 을 읽지 못했다: " + bundleFile + (err.empty() ? "" : " — " + err));
        const Json* s = bundle.get("schema");
        if (!s || s->s.rfind("relaxbundle/1", 0) != 0) throw Stop(kBadInput, "bundle 이 relaxbundle 이 낸 bundle.json 이 아니다: " + bundleFile);
        if (const Json* st = first(&bundle, {"status"}); st && st->s != "ok") throw Stop(kBadInput, "덱을 내지 못한 묶음의 기록이다(status " + st->s + "): " + bundleFile);
    }
    const std::string manOut = man.given ? manifestName(out) : std::string();
    {
        std::vector<output_guard::Input> reads{{yaml, "설정"}};
        if (man.given) reads.push_back({man.path, "manifest"});
        if (!bundleFile.empty()) reads.push_back({bundleFile, "bundle"});
        for (const auto& e : fs::directory_iterator(dir, ec)) if (e.is_regular_file(ec)) reads.push_back({e.path().string(), "results 의 파일"});
        std::string why;
        // 앞에 낸 판정이 results 안에 있으면 다시 쓰는 것은 된다 — 솔버의 파일만 지킨다
        reads.erase(std::remove_if(reads.begin(), reads.end(), [&](const output_guard::Input& i) {
            return i.role == "results 의 파일" && i.path.size() > 5 && i.path.substr(i.path.size() - 5) == ".json"; }), reads.end());
        if (output_guard::findClash({out, manOut}, reads, why)) throw Stop(kBadInput, why);
    }

    // ── 읽기 ──
    Runs r;
    std::vector<fs::path> list;
    for (const auto& e : fs::directory_iterator(dir, ec)) if (e.is_regular_file(ec)) list.push_back(e.path());
    std::sort(list.begin(), list.end());
    std::string dynain;
    for (const auto& p : list) {
        const std::string n = p.filename().string();
        const auto took = [&] { r.files.push_back(n); };
        if (fs::file_size(p, ec) == 0) continue;
        if (n == "messag" || (n.rfind("mes", 0) == 0 && n.size() > 3 && n.find_first_not_of("0123456789", 3) == std::string::npos) || n == "d3hsp") { readEnds(p, r); took(); }
        else if (n == "relax") { readRelax(p, r); took(); }
        else if (n == "glstat") { readGlstat(p, r); took(); }
        else if (n == "matsum") { readMatsum(p, r); took(); }
        else if (n == "rcforc") { readRcforc(p, r); took(); }
        else if (n == "nodout") { readNodout(p, r); took(); }
        else if (n == "dynain") { dynain = p.string(); took(); }
        else if (n.rfind("binout", 0) == 0) r.binout = true;
    }
    const std::string lsda = r.binout ? " — binout 만 있다. *DATABASE_ 카드의 BINARY 를 3 으로 두어 글로도 내거나 l2a 로 풀어 넣는다" : "";

    const Json* solve = first(&bundle, {"solve"});
    const Json* modeJ = first(solve, {"solver"});
    const bool implicit = modeJ && modeJ->s == "implicit";
    const bool dr = !implicit && (modeJ || !r.relax.empty());                    // 이완 단계(동적 이완)가 있는 풀이인가
    const double follow = number(first(solve, {"follow_time"}), -1);
    const Json* covers = first(solve, {"follow_covers_half_period"});
    const bool followEnough = covers && covers->b;
    const double tol = number(first(solve, {"tolerance"}), r.tol > 0 ? r.tol : -1), term = number(first(solve, {"relax_time"}), r.term > 0 ? r.term : -1);
    double drEnd = -1;
    if (dr) drEnd = r.pseudo > 0 ? r.pseudo : !r.relax.empty() ? r.relax.back().t : term;

    std::vector<Check> checks;
    std::vector<std::string> assumed;
    const auto add = [&](Check k) { checks.push_back(std::move(k)); };
    const auto verdictOf = [](double v, double l) { return v <= l ? "pass" : "fail"; };

    // ── 왜 끝났나 ──
    std::string by = "unknown";
    {
        Check k;
        k.name = "ended";
        k.status = "unknown";
        if (r.error) { by = "error"; k.status = "fail"; k.detail = "솔버가 오류로 끝났다: " + r.endText; }
        else if (!r.normal) k.detail = "정상으로 끝났다는 글(messag · mes0000 · d3hsp)이 없다 — 아직 돌고 있거나 멈췄다";
        else if (implicit) { by = "time"; k.status = "pass"; k.detail = "암시적 풀이는 끝 시각에서 끝나는 것이 보통이다 — 걸음마다의 수렴은 솔버가 본다. 나머지를 모두 통과해야 합격이다"; }
        else if (dr) {
            const double factor = r.relax.empty() ? std::nan("") : r.relax.back().factor;
            k.value = factor;
            k.limit = tol > 0 ? tol : std::nan("");
            k.basis = "relax 의 마지막 수렴 값";
            if (std::isfinite(factor) && tol > 0 && factor <= tol) { by = "converged"; k.status = "pass"; k.detail = "왜곡 운동에너지의 비가 허용값 아래로 내려가 끝났다"; }
            else if (term > 0 && drEnd > 0 && drEnd >= 0.995 * term) { by = "time"; k.status = "pass"; k.detail = "수렴이 아니라 끝 시각에서 끝났다 — 나머지를 모두 통과해야 합격이다"; }
            else if (std::isfinite(factor) && tol > 0) k.detail = "수렴 값이 허용값보다 큰데 이완의 끝 시각에도 이르지 않았다 — 왜 끝났는지 알 수 없다";
            else k.detail = "relax 파일이나 이완의 허용값 · 끝 시각을 알 수 없다";
        } else { by = "time"; k.status = "pass"; k.detail = "이완 단계가 없는 풀이가 끝 시각에서 끝났다 — 나머지를 모두 통과해야 합격이다"; }
        add(k);
    }

    // ── 운동에너지 ÷ 내부에너지 ──
    {
        Check k;
        k.name = "energy_ratio";
        k.limit = lim.energy;
        k.status = "unknown";
        if (r.ke.t.empty() || r.ie.t.empty() || r.ke.t.size() != r.ie.t.size()) k.detail = "glstat 이 없거나 운동 · 내부에너지를 읽지 못했다" + lsda;
        else {
            const Phases p = split(r.ke.t, drEnd, follow);
            const Span s = p.follow.any() ? p.follow : Span{r.ke.t.size() - 1, r.ke.t.size()};
            double top = 0;
            for (size_t i = s.a; i < s.b; ++i) top = std::max(top, std::fabs(r.ke.v[i]));
            const double ie = std::fabs(r.ie.v.back());
            k.basis = p.follow.any() ? "이완 뒤 감쇠 없이 흘린 구간의 최대 운동에너지 ÷ 마지막 내부에너지" : "마지막 상태";
            if (!(ie > 0)) k.detail = "내부에너지가 0 이다 — 눌린 부품이 없거나 초기응력이 읽히지 않았다";
            else { k.value = top / ie; k.status = verdictOf(k.value, k.limit); }
        }
        add(k);
    }

    // ── 왜곡 운동에너지가 다시 오르나 ──
    {
        Check k;
        k.name = "energy_rise";
        k.limit = lim.rise;
        k.status = "unknown";
        Track e;
        if (implicit) { k.status = "not_applicable"; k.detail = "암시적 풀이"; }
        else {
            if (r.relax.size() >= 6) { for (const auto& x : r.relax) { e.t.push_back(x.t); e.v.push_back(x.now); } k.basis = "relax 의 왜곡 운동에너지"; }
            else if (!r.partKe.empty()) {                    // matsum — 운동에너지에서 강체 이동 몫을 뺀다
                std::map<double, double> sum;
                const auto& t0 = r.partKe.begin()->second.t;
                const Phases p = split(t0, drEnd, follow);
                const Span s = p.relax.any() ? p.relax : p.follow;
                for (size_t i = s.a; i < s.b; ++i) {
                    double v = 0;
                    for (const auto& kv : r.partKe) if (i < kv.second.v.size()) { const auto rb = r.partRigid.find(kv.first); v += kv.second.v[i] - (rb != r.partRigid.end() && i < rb->second.v.size() ? rb->second.v[i] : 0); }
                    e.t.push_back(t0[i]);
                    e.v.push_back(std::max(v, 0.0));
                }
                k.basis = "matsum 의 운동에너지에서 강체 이동 몫을 뺀 값";
            } else if (!r.ke.t.empty()) {
                const Phases p = split(r.ke.t, drEnd, follow);
                const Span s = p.relax.any() ? p.relax : p.follow;
                for (size_t i = s.a; i < s.b; ++i) { e.t.push_back(r.ke.t[i]); e.v.push_back(std::fabs(r.ke.v[i])); }
                k.basis = "glstat 의 전체 운동에너지(강체 이동이 섞여 있다)";
            }
            if (e.v.size() < 6) k.detail = "운동에너지의 이력이 여섯 상태보다 적다 — relax · matsum · glstat 가운데 하나가 필요하다" + lsda;
            else {
                // 튀는 값이 아니라 흐름을 본다 — 시간을 열로 나눠 칸마다의 최댓값이 앞 칸들의 최솟값보다 얼마나 커졌나. 처음 한 칸(풀리기 시작하는 때)은 뺀다
                const size_t n = std::min<size_t>(10, e.v.size() / 2);
                std::vector<double> env(n, 0.0);
                const double t0 = e.t.front(), span = std::max(e.t.back() - t0, 1e-300);
                std::vector<char> any(n, 0);
                double peak = 0;
                for (size_t i = 0; i < e.v.size(); ++i) {
                    const size_t w = std::min(n - 1, static_cast<size_t>(static_cast<double>(n) * (e.t[i] - t0) / span));
                    env[w] = std::max(env[w], e.v[i]);
                    any[w] = 1;
                    peak = std::max(peak, e.v[i]);
                }
                double low = -1, worst = 1;
                size_t where = 0;
                for (size_t w = 0; w < n; ++w) {
                    if (!any[w]) continue;
                    if (low > 0 && env[w] > 1e-3 * peak && env[w] / low > worst) { worst = env[w] / low; where = w; }
                    if (w > 0 || env[w] >= 0.5 * peak) low = low < 0 ? env[w] : std::min(low, env[w]);
                }
                k.value = worst;
                k.status = verdictOf(worst, k.limit);
                if (k.status == "fail") k.detail = "가라앉던 운동에너지가 " + std::to_string(10 * where) + " ~ " + std::to_string(10 * (where + 1)) + " % 구간에서 다시 올랐다 — 감쇠가 약해(감쇠 계수가 1 에 가깝다) 무너지는 신호다";
                if (peak <= 0) { k.status = "pass"; k.detail = "움직임이 없다"; }
            }
        }
        add(k);
    }

    // ── 마지막 구간의 절점 이동 · 반력 변화 ──
    // 이완 동안의 이력이 있으면 그 마지막 몫을, 없고 이어 흘린 구간이 가장 느린 움직임의 반 주기를 덮으면 그 구간 전체를 본다
    const auto window = [&](const std::vector<double>& t, std::string& basis, std::string& why) {
        const Phases p = split(t, drEnd, follow);
        if (p.relax.any()) {
            const Span s = tailOf(t, p.relax, lim.tail);
            if (s.any()) basis = "이완의 마지막 " + std::to_string(static_cast<int>(std::lround(100 * lim.tail))) + " %";
            else why = "이완의 마지막 구간에 상태가 셋보다 적다 — 출력 간격을 줄인다";
            return s;
        }
        if (p.follow.any() && followEnough && p.follow.b - p.follow.a >= 3) { basis = "이완 뒤 감쇠 없이 흘린 구간 전체(가장 느린 움직임의 반 주기를 덮는다)"; return p.follow; }
        why = "이완 동안의 이력이 없다 — *CONTROL_DYNAMIC_RELAXATION 의 IDRFLG 를 -1 로 두거나 이어 흘리는 시간을 늘린다";
        return Span{};
    };
    {
        Check k;
        k.name = "drift";
        k.limit = lim.drift;
        k.status = "unknown";
        if (r.disp.empty()) k.detail = "nodout 이 없거나 절점 변위를 읽지 못했다" + lsda;
        else {
            double worst = 0;
            int node = 0;
            bool ok = true;
            for (const auto& kv : r.disp) {
                const Span s = window(kv.second.t, k.basis, k.detail);
                if (!s.any()) { ok = false; break; }
                const V3& z = kv.second.v[s.b - 1];
                for (size_t i = s.a; i < s.b; ++i) {
                    const V3& a = kv.second.v[i];
                    const double d = norm({{a[0] - z[0], a[1] - z[1], a[2] - z[2]}});
                    if (d > worst) { worst = d; node = kv.first; }
                }
            }
            if (ok) {
                k.value = worst;
                k.status = verdictOf(worst, k.limit);
                k.detail = std::to_string(r.disp.size()) + " 개 절점" + (node ? " · 가장 많이 움직인 절점 " + std::to_string(node) : "");
            }
        }
        add(k);
    }
    const Json* contacts = first(&bundle, {"contacts"});
    size_t inner = 0;
    if (contacts && contacts->type == Json::Type::Array) for (const auto& x : contacts->arr) { const Json* a = first(&x, {"action"}); inner += a && (a->s == "kept" || a->s == "slid"); }
    {
        Check k;
        k.name = "force_change";
        k.limit = lim.force;
        k.status = "unknown";
        if (contacts && inner == 0) { k.status = "not_applicable"; k.detail = "묶음에 접촉이 없다"; }
        else if (r.force.empty()) k.detail = "rcforc 가 없거나 접촉 반력을 읽지 못했다" + lsda;
        else {
            double big = 0, worst = 0;
            int cid = 0;
            for (const auto& kv : r.force) big = std::max(big, norm(kv.second.v.back()));
            size_t quiet = 0;
            bool ok = true;
            for (const auto& kv : r.force) {
                const Span s = window(kv.second.t, k.basis, k.detail);
                if (!s.any()) { ok = false; break; }
                const double end = norm(kv.second.v[s.b - 1]);
                if (!(end > 0.01 * big)) { ++quiet; continue; }
                double lo = end, hi = end;
                for (size_t i = s.a; i < s.b; ++i) { const double f = norm(kv.second.v[i]); lo = std::min(lo, f); hi = std::max(hi, f); }
                if ((hi - lo) / end > worst) { worst = (hi - lo) / end; cid = kv.first; }
            }
            if (ok && quiet == r.force.size()) k.detail = "접촉 반력이 모두 0 이다 — 눌린 힘이 전해지지 않았다";
            else if (ok) {
                k.value = worst;
                k.status = verdictOf(worst, k.limit);
                k.detail = std::to_string(r.force.size() - quiet) + " 개 접촉" + (cid ? " · 가장 많이 바뀐 접촉 " + std::to_string(cid) : "") +
                           (quiet ? " · 가장 큰 반력의 1 % 아래라 뺀 접촉 " + std::to_string(quiet) + " 개" : "");
            }
        }
        add(k);
    }

    // ── 기둥 모델과 견준 압력 · 두께 (이력이 있을 때) ──
    Json parts = jArray();
    std::map<int, double> settled;
    if (const Json* ps = man.given ? man.root.get("parts") : nullptr; ps && ps->type == Json::Type::Array) {
        solver_export::Model dm;
        std::string dynWhy;
        const bool haveDyn = !dynain.empty() && solver_export::buildModel(dynain, dm, dynWhy);
        Check kp, kt;
        kp.name = "pressure";
        kt.name = "thickness";
        kp.limit = lim.pressure;
        kt.limit = lim.thickness;
        kp.basis = "접촉 반력 ÷ 이력의 넓이, 기둥 모델 압력과의 차이";
        kt.basis = "dynain 에서 잰 두께와 기둥 모델 두께의 차이 ÷ 자유 두께";
        double wp = -1, wt = -1;
        std::vector<std::string> np, nt;
        for (const auto& x : ps->arr) {
            const int pid = static_cast<int>(number(first(&x, {"pid"}), 0));
            const Json* pj = first(&x, {"pressure_MPa"});
            const double want = pj && pj->type == Json::Type::Object ? number(first(pj, {"p50"}), std::nan("")) : number(pj, std::nan(""));
            const double area = number(first(&x, {"area_mm2"}), std::nan("")), t0 = number(first(&x, {"free_thickness_mm"}), std::nan("")),
                         t1 = number(first(&x, {"pressed_thickness_mm"}), std::nan(""));
            Json o = jObject();
            put(o, "pid", jInt(pid));
            if (want > 0) {                                   // 눌리지 않는 층(압력 0)은 견주지 않는다
                double f = -1;
                if (contacts && area > 0)
                    for (const auto& k : contacts->arr) {
                        bool in = false;
                        for (const char* side : {"a_pids", "b_pids"}) if (const Json* v = first(&k, {side})) for (const auto& q : v->arr) in = in || q.i == pid;
                        const auto it = r.force.find(static_cast<int>(number(first(&k, {"interface"}), 0)));
                        if (in && it != r.force.end()) f = std::max(f, norm(it->second.v.back()));
                    }
                if (f >= 0) {
                    const double got = f / area;
                    put(o, "pressure_MPa", jReal(got));
                    put(o, "pressure_expected_MPa", jReal(want));
                    put(o, "pressure_ratio", jReal(got / want));
                    wp = std::max(wp, std::fabs(got / want - 1));
                } else np.push_back("PID " + std::to_string(pid) + (!contacts ? " — bundle 이 없어 어느 접촉이 이 부품의 것인지 모른다" : !(area > 0) ? " — 이력에 넓이가 없다" : " — 이 부품의 접촉 반력이 rcforc 에 없다"));
            }
            if (t0 > 0 && t1 > 0) {
                std::string why = haveDyn ? "" : dynain.empty() ? "dynain 이 없다" : "dynain 을 읽지 못했다(" + dynWhy + ")";
                const double got = haveDyn ? thicknessOf(dm, pid, why) : std::nan("");
                if (std::isfinite(got)) {
                    settled[pid] = got;
                    put(o, "thickness_mm", jReal(got));
                    put(o, "thickness_expected_mm", jReal(t1));
                    wt = std::max(wt, std::fabs(got - t1) / t0);
                } else nt.push_back("PID " + std::to_string(pid) + " — " + why);
            }
            parts.arr.push_back(o);
        }
        const auto finish = [&](Check& k, double w, const std::vector<std::string>& none) {
            k.status = "unknown";
            if (w >= 0) { k.value = w; k.status = verdictOf(w, k.limit); }
            if (!none.empty()) { if (k.status != "fail") k.status = "unknown"; for (const auto& s : none) k.detail += (k.detail.empty() ? "재지 못한 부품: " : " · ") + s; }
            else if (w < 0) { k.status = "not_applicable"; k.detail = "이력에 견줄 값이 없다"; }
        };
        finish(kp, wp, np);
        finish(kt, wt, nt);
        add(kp);
        add(kt);
    } else assumed.push_back("이력(manifest)을 주지 않아 압력과 두께는 기둥 모델과 견주지 않았다");
    if (!r.relax.empty() && !(tol > 0)) assumed.push_back("이완의 허용값을 알 수 없어 수렴으로 끝났는지 정하지 못했다 — bundle 을 준다");

    // ── 판정 ──
    size_t failed = 0, unknown = 0;
    for (const auto& k : checks) { failed += k.status == "fail"; unknown += k.status == "unknown"; }
    const std::string verdict = failed ? "fail" : unknown ? "undetermined" : "pass";
    const int code = failed ? kSelfCheck : unknown ? kMissing : kOk;

    Json j = jObject();
    put(j, "schema", jText("relaxjudge/1"));
    put(j, "made_by", jText(versionText()));
    put(j, "verdict", jText(verdict));
    put(j, "exit", jInt(code));
    Json e = jObject();
    put(e, "by", jText(by));
    put(e, "relax_time", jReal(drEnd > 0 ? drEnd : std::nan("")));
    put(e, "relax_time_limit", jReal(term > 0 ? term : std::nan("")));
    put(e, "text", r.endText.empty() ? jNull() : jText(r.endText));
    put(j, "ended", e);
    Json ks = jArray();
    for (const auto& k : checks) {
        Json o = jObject();
        put(o, "name", jText(k.name));
        put(o, "status", jText(k.status));
        put(o, "value", jReal(k.value));
        put(o, "limit", jReal(k.limit));
        if (!k.basis.empty()) put(o, "basis", jText(k.basis));
        if (!k.detail.empty()) put(o, "detail", jText(k.detail));
        ks.arr.push_back(o);
    }
    put(j, "checks", ks);
    if (!parts.arr.empty()) put(j, "parts", parts);
    Json l = jObject();
    put(l, "tail", jReal(lim.tail));
    put(l, "drift", jReal(lim.drift));
    put(l, "force_change", jReal(lim.force));
    put(l, "energy_ratio", jReal(lim.energy));
    put(l, "energy_rise", jReal(lim.rise));
    put(l, "thickness", jReal(lim.thickness));
    put(l, "pressure", jReal(lim.pressure));
    put(j, "limits", l);
    Json fsj = jArray();
    for (const auto& f : r.files) fsj.arr.push_back(jText(f));
    put(j, "files_read", fsj);
    Json as = jArray();
    for (const auto& s : assumed) as.arr.push_back(jText(s));
    as.arr.push_back(jText("남은 겹침의 깊이와 붙은 절점의 비율은 보지 않는다 — 글 출력에 없다"));
    put(j, "not_checked", as);

    staged_write::StagedFiles files;
    std::string why;
    if (!files.writeText(out, dump(j), why)) throw Stop(kInternal, "판정을 쓰지 못했다: " + why);
    if (man.given) {
        std::vector<std::pair<std::string, std::string>> read{{"bundle", bundleFile}};
        for (const auto& f : r.files) read.push_back({"results", deckscan::joinPath(dir, f)});
        man.stamp(kOp, verdict == "pass" ? "relaxed" : "", read);
        put(man.root, "judge", j);
        for (auto& kv : man.root.obj)
            if (kv.first == "parts") for (auto& p : kv.second.arr)
                if (const auto it = settled.find(static_cast<int>(number(first(&p, {"pid"}), 0))); it != settled.end())
                    put(p, "relaxed_thickness_mm", jReal(it->second));
        if (!files.writeText(manOut, dump(man.root), why)) throw Stop(kInternal, "이력을 쓰지 못했다: " + why);
        if (!files.commit(manOut, why)) throw Stop(kInternal, "이력을 바꿔 넣지 못했다: " + why);
    }
    if (!files.commit(out, why)) throw Stop(kInternal, "판정을 바꿔 넣지 못했다: " + why);
    say(console, files.takeNotes(), kOp);

    const auto show = [](double v) { char b[32]; std::snprintf(b, sizeof(b), "%.4g", v); return std::isfinite(v) ? std::string(b) : std::string("-"); };
    std::vector<std::string> bad;
    for (const auto& k : checks) {
        const std::string row = k.name + " " + k.status + " · 값 " + show(k.value) + " · 기준 " + show(k.limit) + (k.detail.empty() ? "" : " — " + k.detail);
        console.println("[relaxjudge] " + row);
        if (k.status == "fail" || (!failed && k.status == "unknown")) bad.push_back(row);
    }
    console.println("[relaxjudge] 판정 " + std::string(failed ? "불합격" : unknown ? "판정 못 함" : "합격") + " · 끝난 까닭 " + by + "  -> " + out);
    if (code != kOk) {
        bad.insert(bad.begin(), failed ? "불합격 — 덜 풀렸거나 무너졌다. 이 상태를 낙하 덱에 옮기지 마십시오" : "판정 못 함 — 출력이 모자라 풀렸는지 알 수 없다(합격이 아니다)");
        throw Stop(code, bad);
    }
    return kOk;
}

}  // namespace

int runRelaxJudge(const std::string& yamlFile, ConsoleOutput& console) { return relaxkit::run(kOp, console, body, yamlFile); }
