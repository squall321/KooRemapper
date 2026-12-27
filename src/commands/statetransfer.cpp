// 이완이 끝난 솔버 상태(dynain — 좌표 · 응력 · 이력 변수)를 낙하 덱의 고른 부품에 요소 · 절점 번호로 옮긴다. 다른 부품 · 강체 · 카드는 그대로다
//
// 차례 — 설정 → 덱(인클루드를 펼친)과 dynain 을 읽는다 → 부품마다 응력으로 옮길지 기준 형상으로 옮길지 정한다 → 짝 없는 요소 · 다른 연결 · 다른 자세를
// 거절한다 → 절점 줄의 좌표만 바꾸고, 그 요소의 옛 초기응력을 걷고 새 카드를 넣는다 → 임시 파일을 되읽어 견준다 → 바꿔 넣는다.
// dynain 의 *NODE · *ELEMENT 는 옮기지 않는다 — 그대로 끌어오면 두 번 정의된다. 끝 코드가 0 이 아니면 덱을 남기지 않는다(보고는 남는다).
#include "statetransfer.h"

#include "cli/ConsoleOutput.h"
#include "commands/relax_kit.h"
#include "core/Platform.h"
#include "export/ExportModel.h"
#include "parser/CardCut.h"
#include "parser/DeckNewline.h"
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"
#include "parser/FoamReference.h"
#include "parser/IncludeClosure.h"
#include "parser/KFileReader.h"
#include "parser/OutputGuard.h"
#include "util/MidNodeOrder.h"
#include "util/StagedWrite.h"
#include "util/YamlComment.h"

#include <algorithm>
#include <cmath>
#include <map>
#include <set>
#include <unordered_map>

using namespace KooRemapper;
using namespace KooRemapper::relaxkit;
using solver_export::Family;
using solver_export::Model;
using Lines = std::vector<std::string>;
using V3 = std::array<double, 3>;

namespace {

constexpr const char* kOp = "statetransfer";
constexpr const char* kRef = "*INITIAL_FOAM_REFERENCE_GEOMETRY";

// 자세 — x' = R (x - c) + c + t
struct Pose {
    double R[3][3] = {{1, 0, 0}, {0, 1, 0}, {0, 0, 1}};
    V3 c{{0, 0, 0}}, t{{0, 0, 0}};
    bool turn = false, move = false;
    V3 at(const V3& x) const {
        if (!move) return x;
        V3 y = t;
        for (size_t i = 0; i < 3; ++i) {
            y[i] += c[i];
            for (size_t j = 0; j < 3; ++j) y[i] += R[i][j] * (x[j] - c[j]);
        }
        return y;
    }
    // σ' = R σ Rᵀ. 차례는 xx yy zz xy yz zx
    std::array<double, 6> stress(const std::array<double, 6>& s) const {
        const double S[3][3] = {{s[0], s[3], s[5]}, {s[3], s[1], s[4]}, {s[5], s[4], s[2]}};
        double T[3][3] = {};
        for (int i = 0; i < 3; ++i)
            for (int j = 0; j < 3; ++j)
                for (int k = 0; k < 3; ++k)
                    for (int l = 0; l < 3; ++l) T[i][j] += R[i][k] * S[k][l] * R[j][l];
        return {{T[0][0], T[1][1], T[2][2], T[0][1], T[1][2], T[2][0]}};
    }
};

V3 three(const Conf& c, const std::string& key) {
    const auto v = c.reals(key);
    if (v.empty()) return {{0, 0, 0}};
    if (v.size() != 3) throw Stop(kBadInput, key + " 는 수 셋이어야 한다 — [x, y, z]");
    return {{v[0], v[1], v[2]}};
}

Pose poseOf(const Conf& c) {
    Pose p;
    if (!c.at("rotate")) return p;
    c.only("rotate", {"axis", "angle", "matrix", "center", "translate"});
    p.c = three(c, "rotate.center");
    p.t = three(c, "rotate.translate");
    p.move = true;
    const bool byAxis = c.at("rotate.axis") || c.at("rotate.angle");
    if (byAxis == (c.at("rotate.matrix") != nullptr)) throw Stop(kBadInput, "rotate 에는 axis 와 angle(도), 또는 matrix(아홉 수) 가운데 하나를 적는다");
    if (byAxis) {
        const V3 a = three(c, "rotate.axis");
        const double len = std::sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]);
        if (!(len > 0) || !c.at("rotate.angle")) throw Stop(kBadInput, "rotate 에는 길이가 0 이 아닌 axis 와 angle(도)이 함께 있어야 한다");
        const double q = c.real("rotate.angle", 0) * std::acos(-1.0) / 180.0, s = std::sin(q), k = std::cos(q);
        const double u[3] = {a[0] / len, a[1] / len, a[2] / len};
        const double X[3][3] = {{0, -u[2], u[1]}, {u[2], 0, -u[0]}, {-u[1], u[0], 0}};
        for (int i = 0; i < 3; ++i)
            for (int j = 0; j < 3; ++j) p.R[i][j] = (i == j ? k : 0.0) + s * X[i][j] + (1 - k) * u[i] * u[j];
    } else {
        const auto m = c.reals("rotate.matrix");
        if (m.size() != 9) throw Stop(kBadInput, "rotate.matrix 는 수 아홉이어야 한다 — 행마다 셋");
        for (int i = 0; i < 9; ++i) p.R[i / 3][i % 3] = m[static_cast<size_t>(i)];
        double worst = 0;
        for (int i = 0; i < 3; ++i)
            for (int j = 0; j < 3; ++j) {
                double d = 0;
                for (int k = 0; k < 3; ++k) d += p.R[i][k] * p.R[j][k];
                worst = std::max(worst, std::fabs(d - (i == j ? 1.0 : 0.0)));
            }
        const auto& R = p.R;
        const double det = R[0][0] * (R[1][1] * R[2][2] - R[1][2] * R[2][1]) - R[0][1] * (R[1][0] * R[2][2] - R[1][2] * R[2][0]) + R[0][2] * (R[1][0] * R[2][1] - R[1][1] * R[2][0]);
        if (worst > 1e-4 || det < 0) throw Stop(kBadInput, "rotate.matrix 가 회전 행렬이 아니다(직교하지 않거나 거울 반사다)");
    }
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) p.turn = p.turn || std::fabs(p.R[i][j] - (i == j ? 1.0 : 0.0)) > 1e-12;
    return p;
}

struct Side {   // 덱이나 dynain 하나에서 꺼낸 솔리드와 절점
    Model m;
    std::unordered_map<int, size_t> solid;   // 요소 번호 → m.elems 차례
    std::vector<int> nodesOf(size_t e) const {
        const auto& x = m.elems[e];
        std::vector<int> v;
        for (int k = 0; k < x.n; ++k) if (const int n = m.nodesOf(x)[k]; n > 0) v.push_back(n);
        return v;
    }
    void read(const std::string& path, const char* what) {
        std::string why;
        if (!solver_export::readAsWritten(path, m, why)) throw Stop(kBadInput, std::string(what) + " 를 읽지 못했다: " + path + " — " + why);
        for (size_t e = 0; e < m.elems.size(); ++e)
            if (m.elems[e].family == Family::Solid) solid.emplace(m.elems[e].id, e);
    }
};

bool sameCell(std::vector<int> a, std::vector<int> b) {
    if (a == b) return true;                       // 축퇴 요소는 겹친 절점을 적는 꼴이 다를 수 있다 — 쓰는 절점이 같으면 같은 요소다
    const auto uniq = [](std::vector<int>& v) { std::sort(v.begin(), v.end()); v.erase(std::unique(v.begin(), v.end()), v.end()); };
    uniq(a);
    uniq(b);
    return a == b && a.size() < 8;
}

std::string some(const std::set<int>& ids, size_t n = 8) {
    std::string s;
    size_t k = 0;
    for (int i : ids) {
        if (k++ == n) { s += " …"; break; }
        s += (s.empty() ? "" : " · ") + std::to_string(i);
    }
    return s;
}

struct Part {
    int pid = 0;
    std::string name;
    bool rigid = false, refgeom = false;
    std::vector<size_t> elems;                     // 덱의 솔리드
    size_t other = 0;                              // 셸 · 두께 셸 · 보
    size_t written = 0, replaced = 0;
    double maxShift = 0;
};

struct Job {
    Conf c;
    std::string model, dynain, output, report, reference;
    std::set<int> pids;
    Pose pose;
    bool keepHistory = false, allowUnmatched = false;
    Manifest man;
    Json rep = jObject();
    staged_write::StagedFiles files;
    std::vector<std::string> warned;
    ConsoleOutput* console = nullptr;

    void warn(const std::string& s) { warned.push_back(s); console->warning(std::string("[") + kOp + "] " + s); }
    void config(const std::string& yaml);
    void writeReport(const char* status, int code, const std::vector<std::string>& why);
    void go();
};

void Job::config(const std::string& yaml) {
    c.load(kOp, yaml);
    c.only("", {"model", "dynain", "output", "parts", "rotate", "reference", "manifest", "history", "unmatched", "max_shift", "report"});
    model = c.file("model");
    dynain = c.file("dynain");
    output = c.file("output");
    if (model.empty()) throw Stop(kBadInput, "model: 이 필요하다 — 상태를 받을 낙하 덱");
    if (dynain.empty()) throw Stop(kBadInput, "dynain: 이 필요하다 — 이완이 끝날 때 솔버가 낸 dynain");
    if (output.empty()) throw Stop(kBadInput, "output: 이 필요하다");
    if (output.size() < 2 || (output.substr(output.size() - 2) != ".k" && (output.size() < 4 || output.substr(output.size() - 4) != ".key"))) output += ".k";
    pids = c.ids("parts");
    if (pids.empty()) throw Stop(kBadInput, "parts: 가 필요하다 — 옮길 부품의 번호. 여기 없는 부품은 그대로 둔다");
    pose = poseOf(c);
    const std::string h = c.text("history", "refuse"), u = c.text("unmatched", "refuse");
    if (h != "refuse" && h != "keep") throw Stop(kBadInput, "history 는 refuse 또는 keep 이어야 한다: " + h);
    if (u != "refuse" && u != "allow") throw Stop(kBadInput, "unmatched 는 refuse 또는 allow 여야 한다: " + u);
    keepHistory = h == "keep";
    allowUnmatched = u == "allow";
    reference = c.file("reference");
    report = c.file("report");
    if (report.empty()) report = output.substr(0, output.rfind('.')) + ".statetransfer.json";
    man.load(kOp, c.file("manifest"));
    std::vector<output_guard::Input> reads = output_guard::configAndModel(yaml, model);
    reads.push_back({dynain, "dynain"});
    if (!reference.empty()) reads.push_back({reference, "reference"});
    if (man.given) reads.push_back({man.path, "manifest"});
    std::string why;
    if (output_guard::findClash({output, report, man.given ? manifestName(output) : std::string()}, reads, why)) throw Stop(kBadInput, why);
}

void Job::writeReport(const char* status, int code, const std::vector<std::string>& why) {
    Json r = jObject(), w = jArray(), n = jArray();
    put(r, "schema", jText("statetransfer.report/1"));
    put(r, "made_by", jText(versionText()));
    put(r, "status", jText(status));
    put(r, "exit", jInt(code));
    for (const auto& s : why) w.arr.push_back(jText(s));
    put(r, "reasons", w);
    for (auto& kv : rep.obj) put(r, kv.first, kv.second);
    Json ws = jArray();
    for (const auto& s : warned) ws.arr.push_back(jText(s));
    put(r, "warnings", ws);
    n.arr.push_back(jText("옮긴 초기응력을 솔버가 그 값으로 받아들이는지는 돌려 보지 못했다(LS-DYNA 로 재지 않았다). 첫 상태의 응력을 이 덱의 값과 견주십시오"));
    n.arr.push_back(jText("접촉력은 dynain 에 없다 — 낙하 앞에 짧은 이완으로 균형을 다시 맞춘다"));
    put(r, "not_verified", n);
    std::string err;
    if (!files.writeText(report, dump(r), err) || !files.commit(report, err)) console->warning(std::string("[") + kOp + "] 보고를 쓰지 못했다: " + err);
}

void Job::go() {
    put(rep, "model", fileMark(model));
    put(rep, "dynain", fileMark(dynain));
    if (const Json* v = man.given ? first(man.root.get("judge"), {"verdict"}) : nullptr; v && v->type == Json::Type::String && v->s == "fail")
        throw Stop(kRefused, "이력의 이완 판정이 불합격이다 — 덜 풀렸거나 무너진 상태라 옮기지 않는다. 다시 풀고 relaxjudge 를 통과한 이력을 주십시오");

    Side deck, dyn;
    deck.read(model, "model");
    if (const std::string w = midorder::tet10OrderWarning(model); !w.empty()) warn(w);
    dyn.read(dynain, "dynain");
    const Lines& L = deck.m.deck.lines;
    const int fw = deck.m.deck.fieldWidth;

    // ── 부품 ──
    std::map<int, Part> parts;
    std::set<int> rigidNodes, absent;
    for (int p : pids) { parts[p].pid = p; absent.insert(p); }
    std::map<int, bool> rigidPart;
    const std::set<int> rigids = rigidMids(L);
    for (const auto& kv : deck.m.parts) rigidPart[kv.first] = rigids.count(kv.second.mid) > 0;
    std::map<int, std::set<int>> usedBy;           // 옮길 절점 → 그것을 쓰는 표 밖의 파트
    for (size_t e = 0; e < deck.m.elems.size(); ++e) {
        const auto& x = deck.m.elems[e];
        if (rigidPart[x.pid]) for (int n : deck.nodesOf(e)) rigidNodes.insert(n);
        const auto it = parts.find(x.pid);
        if (it == parts.end()) continue;
        absent.erase(x.pid);
        if (x.family == Family::Solid) it->second.elems.push_back(e);
        else ++it->second.other;
    }
    if (!absent.empty()) throw Stop(kMissing, "parts 에 적은 부품의 요소가 model 에 없다: PID " + some(absent));
    for (auto& kv : parts) { kv.second.rigid = rigidPart[kv.first]; kv.second.name = deck.m.parts[kv.first].title; }

    // ── 기준 형상 줄 — reference 파일 → dynain 순으로 새 줄을, 둘 다 없으면 덱의 줄을 그대로 쓴다 ──
    std::map<int, V3> fresh;
    std::string ramp;
    const Lines refLines = reference.empty() ? Lines() : readLines(reference);
    const auto rampOf = [&](const Lines& from, size_t card, size_t line, int width) {   // 덱의 폭으로 다시 적는다
        const auto f = cardcut::cut(from[line], keywordFieldWidth(from[card], width) >= 20 ? 20 : 10).f;
        const std::string v = f.empty() ? "" : f[0];
        return std::string(std::max<size_t>(fw >= 20 ? 20 : 10, v.size()) - v.size(), ' ') + v;
    };
    const auto takeRows = [&](const Lines& from, int width) {
        for (const auto& r : foamref::rows(from, width).rows) fresh[r.nid] = {{r.x.x, r.x.y, r.x.z}};
        for (size_t i = 0; i < from.size(); ++i)   // `_RAMP` 의 걸음 수 한 줄
            if (deckscan::isKeywordLine(from[i]) && deckscan::kwBare(deckscan::keywordToken(from[i])) == std::string(kRef) + "_RAMP")
                for (size_t j = i + 1; j < from.size(); ++j) if (deckscan::isDataLine(from[j])) { ramp = rampOf(from, i, j, width); break; }
    };
    if (!reference.empty()) {
        takeRows(refLines, deckFieldWidth(refLines));
        if (fresh.empty()) throw Stop(kBadInput, std::string("reference 에 ") + kRef + " 줄이 없다: " + reference);
    } else takeRows(dyn.m.deck.lines, dyn.m.deck.fieldWidth);
    std::map<int, V3> old;
    for (const auto& r : foamref::rows(L, fw).rows) old[r.nid] = {{r.x.x, r.x.y, r.x.z}};
    const auto hasRow = [&](int n) { return fresh.count(n) > 0 || old.count(n) > 0; };

    std::vector<size_t> setBlocks;
    const auto had = stressBlocks(L, fw, "model", &setBlocks);
    if (!setBlocks.empty()) throw Stop(kRefused, "model 에 세트로 적은 초기응력(*INITIAL_STRESS_SOLID_SET)이 있다 — 어느 요소의 응력을 바꿔야 할지 알 수 없다. 요소마다 적은 카드로 풀어 주십시오");
    std::unordered_map<int, std::pair<const Lines*, StressCard>> stress;
    size_t twice = 0;
    for (const auto& b : stressBlocks(dyn.m.deck.lines, dyn.m.deck.fieldWidth, "dynain"))
        for (const auto& s : b.cards)
            if (!stress.emplace(s.eid, std::make_pair(&dyn.m.deck.lines, s)).second) ++twice;
    if (twice) throw Stop(kRefused, "dynain 에 초기응력이 두 벌인 요소가 " + std::to_string(twice) + " 개 있다 — 어느 것이 맞는지 알 수 없다");

    // ── 짝 ──
    std::set<int> noStress, noElem, noNode, otherConn, otherPid, extra, shells;
    std::set<int> move;
    size_t refElems = 0, badHistory = 0;
    for (auto& kv : parts) {
        Part& p = kv.second;
        if (p.rigid) continue;
        if (p.other) shells.insert(p.pid);
        size_t all = 0;
        for (size_t e : p.elems) { const auto ns = deck.nodesOf(e); all += std::all_of(ns.begin(), ns.end(), hasRow); }
        p.refgeom = all > 0 && all == p.elems.size();
        const Json* mp = man.part(p.pid);
        const Json* method = first(mp, {"method"});
        const std::string says = method && method->type == Json::Type::String ? method->s : std::string();
        if (all > 0 && !p.refgeom)
            throw Stop(kRefused, "PID " + std::to_string(p.pid) + " 의 요소 일부(" + std::to_string(all) + " / " + std::to_string(p.elems.size()) + ")만 기준 형상 줄을 가졌다 — 한 부품은 응력이나 기준 형상 하나로만 옮긴다");
        if (!says.empty() && (says == "refgeom") != p.refgeom)
            throw Stop(kRefused, "PID " + std::to_string(p.pid) + " 는 이력에 " + says + " 로 적혀 있는데 " + (p.refgeom ? "기준 형상 줄이 있다" : "기준 형상 줄이 없다 — 그 파일을 reference 에 주십시오"));
        for (size_t e : p.elems) {
            const int eid = deck.m.elems[e].id;
            const auto d = dyn.solid.find(eid);
            if (d == dyn.solid.end()) { noElem.insert(eid); continue; }
            if (dyn.m.elems[d->second].pid != p.pid) { otherPid.insert(eid); continue; }
            if (!sameCell(deck.nodesOf(e), dyn.nodesOf(d->second))) { otherConn.insert(eid); continue; }
            if (p.refgeom) { ++refElems; }
            else if (const auto s = stress.find(eid); s == stress.end()) { noStress.insert(eid); continue; }
            else if (pose.turn && s->second.second.history() > 0) ++badHistory;
            for (int n : deck.nodesOf(e)) {
                if (!dyn.m.node(n)) noNode.insert(n);
                else if (!rigidNodes.count(n)) move.insert(n);
            }
        }
    }
    size_t dynOther = 0;
    for (const auto& kv : dyn.solid) {
        const int pid = dyn.m.elems[kv.second].pid;
        if (!parts.count(pid)) ++dynOther;
        else if (!deck.solid.count(kv.first)) extra.insert(kv.first);
    }
    Json el = jObject();
    put(el, "in_dynain", jInt(static_cast<long long>(dyn.solid.size())));
    put(el, "stress_in_dynain", jInt(static_cast<long long>(stress.size())));
    put(el, "dropped_other_parts", jInt(static_cast<long long>(dynOther)));
    put(el, "unmatched_in_deck", jInt(static_cast<long long>(noElem.size() + noStress.size())));
    put(el, "unmatched_in_dynain", jInt(static_cast<long long>(extra.size())));
    put(rep, "elements", el);

    std::vector<std::string> no;
    if (!otherPid.empty()) no.push_back("같은 번호의 요소가 dynain 에서는 다른 파트다: 요소 " + some(otherPid) + " (" + std::to_string(otherPid.size()) + " 개)");
    if (!otherConn.empty()) no.push_back("같은 번호의 요소가 다른 절점을 쓴다 — 메시가 바뀌었다: 요소 " + some(otherConn) + " (" + std::to_string(otherConn.size()) + " 개)");
    if (!noNode.empty()) no.push_back("옮길 요소의 절점이 dynain 에 없다: 절점 " + some(noNode) + " (" + std::to_string(noNode.size()) + " 개)");
    if (badHistory && !keepHistory)
        no.push_back("돌려야 하는데 이력 변수가 있는 요소가 " + std::to_string(badHistory) + " 개다 — 이력 변수 가운데 텐서가 있으면 함께 돌려야 하는데 재료마다 뜻이 달라 알 수 없다. "
                     "방향이 없는 값뿐이면 history: keep 을 적는다");
    if (!allowUnmatched) {
        if (!noElem.empty()) no.push_back("덱의 요소가 dynain 에 없다: 요소 " + some(noElem) + " (" + std::to_string(noElem.size()) + " 개)");
        if (!noStress.empty()) no.push_back("dynain 에 응력이 없는 요소가 있다: 요소 " + some(noStress) + " (" + std::to_string(noStress.size()) + " 개)");
        if (!extra.empty()) no.push_back("dynain 의 요소가 덱에 없다: 요소 " + some(extra) + " (" + std::to_string(extra.size()) + " 개)");
        if (!shells.empty()) no.push_back("솔리드가 아닌 요소가 있는 부품이다: PID " + some(shells) + " — 셸 · 두께 셸 · 보의 응력은 옮기지 못한다(좌표만 옮기려면 unmatched: allow)");
        if (!no.empty() && (noElem.size() + noStress.size() + extra.size() + shells.size()) > 0) no.push_back("짝 없는 것을 남기고 옮기려면 unmatched: allow 를 적는다 — 그 요소는 덱에 있던 그대로다");
    } else if (noElem.size() + noStress.size() + extra.size() + shells.size() > 0)
        warn("짝 없는 요소를 덱에 있던 그대로 둔다 — 덱 " + std::to_string(noElem.size() + noStress.size()) + " 개 · dynain " + std::to_string(extra.size()) + " 개 · 솔리드가 아닌 부품 " + std::to_string(shells.size()) + " 개");
    if (!no.empty()) throw Stop(kRefused, no);
    for (int p : shells) for (size_t e = 0; e < deck.m.elems.size(); ++e)   // unmatched: allow — 셸은 좌표만
        if (deck.m.elems[e].pid == p && deck.m.elems[e].family != Family::Solid)
            for (int n : deck.nodesOf(e)) if (dyn.m.node(n) && !rigidNodes.count(n)) move.insert(n);

    // ── 새 자리 ──
    std::map<int, V3> to;
    V3 lo{{1e300, 1e300, 1e300}}, hi{{-1e300, -1e300, -1e300}};
    std::vector<double> shifts;
    double worst = 0, heldBack = 0;
    int worstNode = 0;
    for (int n : move) {
        const auto* a = deck.m.node(n);
        const auto* b = dyn.m.node(n);
        const V3 x = pose.at({{b->x, b->y, b->z}}), was{{a->x, a->y, a->z}};
        to[n] = x;
        double d = 0;
        for (size_t k = 0; k < 3; ++k) { d += (x[k] - was[k]) * (x[k] - was[k]); lo[k] = std::min(lo[k], was[k]); hi[k] = std::max(hi[k], was[k]); }
        d = std::sqrt(d);
        shifts.push_back(d);
        if (d > worst) { worst = d; worstNode = n; }
    }
    for (int n : rigidNodes) {                         // 강체에 붙은 절점은 원래 자리를 지킨다 — dynain 이 옮겨 놓았으면 말한다
        const auto* a = deck.m.node(n);
        const auto* b = dyn.m.node(n);
        if (!a || !b) continue;
        const V3 x = pose.at({{b->x, b->y, b->z}});
        heldBack = std::max(heldBack, std::sqrt(std::pow(x[0] - a->x, 2) + std::pow(x[1] - a->y, 2) + std::pow(x[2] - a->z, 2)));
    }
    std::sort(shifts.begin(), shifts.end());
    const double diag = move.empty() ? 0 : std::sqrt(std::pow(hi[0] - lo[0], 2) + std::pow(hi[1] - lo[1], 2) + std::pow(hi[2] - lo[2], 2));
    const double limit = c.text("max_shift", "auto") == "auto" ? 0.1 * diag : c.real("max_shift", 0);
    std::set<int> shared;
    for (size_t e = 0; e < deck.m.elems.size(); ++e)
        if (!parts.count(deck.m.elems[e].pid)) for (int n : deck.nodesOf(e)) if (to.count(n)) { shared.insert(n); usedBy[n].insert(deck.m.elems[e].pid); }
    Json nd = jObject();
    put(nd, "in_dynain", jInt(static_cast<long long>(dyn.m.nodes.size())));
    put(nd, "in_deck", jInt(static_cast<long long>(deck.m.nodes.size())));
    put(nd, "moved", jInt(static_cast<long long>(to.size())));
    put(nd, "kept", jInt(static_cast<long long>(deck.m.nodes.size() - to.size())));
    put(nd, "shared_with_other_parts", jInt(static_cast<long long>(shared.size())));
    put(nd, "max_shift", jReal(worst));
    put(nd, "max_shift_node", jInt(worstNode));
    put(nd, "median_shift", jReal(shifts.empty() ? 0 : shifts[shifts.size() / 2]));
    put(nd, "shift_limit", jReal(limit));
    put(nd, "rigid_node_offset", jReal(heldBack));
    put(rep, "nodes", nd);
    if (worst > limit)
        throw Stop(kRefused, "절점 " + std::to_string(worstNode) + " 이 " + e16(worst) + " 만큼 움직인다 — 한도 " + e16(limit) + " 를 넘는다. 덱의 자세나 자리가 dynain 과 다르면 rotate(center · translate)를 적고, 맞는 값이면 max_shift 를 적는다");
    if (!shared.empty()) {
        std::set<int> who;
        for (const auto& kv : usedBy) who.insert(kv.second.begin(), kv.second.end());
        warn("옮기는 절점 " + std::to_string(shared.size()) + " 개를 표 밖의 부품(PID " + some(who) + ")도 쓴다 — 그 부품의 요소는 모양만 바뀌고 응력은 그대로다. 함께 풀었으면 parts 에 더한다");
    }
    if (heldBack > 1e-6 * std::max(diag, 1e-6))                // 글로 적으며 생기는 끝자리보다 크면 움직인 것이다
        warn("강체에 붙은 절점은 원래 자리를 지켰는데 dynain 에서는 " + e16(heldBack) + " 만큼 떨어져 있다 — 이완 동안 강체가 움직였다. 강체를 고정하고 다시 풀거나 강체의 자리도 맞춘다");
    for (const auto& kv : parts)
        if (kv.second.rigid) warn("PID " + std::to_string(kv.first) + " 는 강체다 — 좌표도 응력도 옮기지 않는다");

    // ── 덱 줄 ──
    std::set<int> newStress;                           // 새 응력을 받는 요소
    std::set<int> cleared;                             // 옛 응력을 걷는 요소(기준 형상으로 가는 부품까지)
    for (auto& kv : parts) {
        Part& p = kv.second;
        if (p.rigid) continue;
        for (size_t e : p.elems) {
            const int eid = deck.m.elems[e].id;
            if (noElem.count(eid) || noStress.count(eid)) continue;
            cleared.insert(eid);
            if (!p.refgeom) { newStress.insert(eid); ++p.written; }
            for (int n : deck.nodesOf(e)) {
                const auto it = to.find(n);
                if (it == to.end()) continue;
                const auto* a = deck.m.node(n);
                p.maxShift = std::max(p.maxShift, std::sqrt(std::pow(it->second[0] - a->x, 2) + std::pow(it->second[1] - a->y, 2) + std::pow(it->second[2] - a->z, 2)));
            }
        }
    }
    std::vector<char> drop(L.size(), 0);
    size_t replaced = 0;
    for (const auto& b : had) {
        size_t keep = 0;
        for (const auto& s : b.cards) {
            if (!cleared.count(s.eid)) { ++keep; continue; }
            ++replaced;
            for (auto& kv : parts) if (deck.m.elems[deck.solid.at(s.eid)].pid == kv.first) ++kv.second.replaced;
            drop[s.card] = 1;
            for (size_t d : s.data) drop[d] = 1;
        }
        if (!keep) for (size_t i = b.kw; i < b.end; ++i) drop[i] = 1;
    }
    // 옮기는 부품의 기준 형상 줄 — 새 줄이 있으면 옛 줄을 걷는다. 응력으로 가는 부품에는 줄이 없다(위에서 갈랐다)
    std::map<int, V3> refOut;
    for (const auto& kv : parts)
        if (kv.second.refgeom)
            for (size_t e : kv.second.elems) for (int n : deck.nodesOf(e)) if (const auto f = fresh.find(n); f != fresh.end()) refOut[n] = pose.at(f->second);
    size_t refLeft = 0;
    std::map<size_t, size_t> refIn;                     // 블록 시작 → 남은 줄 수
    for (const auto& r : foamref::rows(L, fw).rows) {
        if (refOut.count(r.nid)) drop[r.line] = 1;
        else ++refLeft;
    }
    for (const auto& b : cardcut::blocks(L)) {
        if (!foamref::isCard(b.kw)) continue;
        const size_t head = b.kw == std::string(kRef) + "_RAMP" ? 1 : 0;
        bool any = false;
        for (size_t k = head; k < b.data.size(); ++k) any = any || !drop[b.data[k]];
        if (any) continue;
        size_t end = b.kwLine + 1;
        while (end < L.size() && !deckscan::isKeywordLine(L[end])) ++end;
        for (size_t i = b.kwLine; i < end; ++i) drop[i] = 1;
        if (head && !b.data.empty() && ramp.empty() && !refOut.empty()) ramp = rampOf(L, b.kwLine, b.data[0], fw);
    }

    Lines out;
    out.reserve(L.size() + 4 * newStress.size());
    int width = 0;                                      // *NODE 블록 안이면 정수 칸 폭
    size_t lines = 0;
    const size_t stop = deckscan::firstEndLine(L);
    for (size_t i = 0; i < stop; ++i) {
        if (deckscan::isKeywordLine(L[i]))
            width = deckscan::kwBare(deckscan::keywordToken(L[i])) == "*NODE" ? keywordFieldWidth(L[i], fw) : 0;
        else if (width && deckscan::isDataLine(L[i]) && !drop[i]) {
            const auto it = to.find(deckscan::nodeLineId(L[i], width));
            int id = 0;
            double was[3];
            if (it != to.end() && deckscan::readNodeLine(L[i], width, id, was) && (was[0] != it->second[0] || was[1] != it->second[1] || was[2] != it->second[2])) {
                std::string_view f[6];
                deckscan::splitNodeLine(L[i], width, f);
                const auto cell = [&](const std::string& s, int w) { return std::string(static_cast<size_t>(std::max(0, w - static_cast<int>(s.size()))), ' ') + s; };
                std::string s = cell(std::to_string(id), width);
                for (size_t k = 0; k < 3; ++k) s += cell(e16(it->second[k]), realFieldWidth(width));
                if (!f[4].empty() || !f[5].empty()) s += cell(std::string(f[4]), width) + cell(std::string(f[5]), width);
                out.push_back(s);
                ++lines;
                continue;
            }
        }
        if (!drop[i]) out.push_back(L[i]);
    }
    if (!newStress.empty()) {
        out.push_back(std::string("$ statetransfer: ") + Platform::getFilename(dynain) + " 의 응력 · 이력 변수 — 요소 " + std::to_string(newStress.size()) + " 개");
        int open = 0;                                    // 카드 줄은 dynain 의 글자 그대로다 — 폭이 덱과 다르면 키워드에 적는다
        for (int eid : newStress) {
            const auto& s = stress.at(eid);
            if (s.second.width != open) {
                open = s.second.width;
                out.push_back(include_closure::signedKeyword("*INITIAL_STRESS_SOLID", (open >= 20) == (fw >= 20) ? 0 : open >= 20 ? '+' : '-'));
            }
            if (!pose.turn) { out.push_back((*s.first)[s.second.card]); for (size_t d : s.second.data) out.push_back((*s.first)[d]); continue; }
            std::vector<std::array<double, 6>> v;
            if (!stressOf(*s.first, s.second, v)) throw Stop(kRefused, "dynain 에서 요소 " + std::to_string(eid) + " 의 응력을 수로 읽지 못했다");
            for (auto& x : v) x = pose.stress(x);
            for (auto& l : withStress(*s.first, s.second, v)) out.push_back(std::move(l));
        }
    }
    if (!refOut.empty()) {
        out.push_back("$ statetransfer: 힘이 없을 때의 자리 — 절점 " + std::to_string(refOut.size()) + " 개");
        out.push_back(ramp.empty() ? kRef : std::string(kRef) + "_RAMP");
        if (!ramp.empty()) out.push_back(ramp);
        for (const auto& kv : refOut) out.push_back(foamref::rowLine(kv.first, Vector3D(kv.second[0], kv.second[1], kv.second[2]), fw));
    }
    out.push_back("*END");

    // ── 쓰고 되읽는다 ──
    std::string text, tmp, why;
    for (const auto& l : out) { text += l; text += '\n'; }
    text = deck_newline::apply(text, deck_newline::detect(model));
    staged_write::sweepStale(output);
    if (!files.reserve(output, ".k", tmp, why)) throw Stop(kBadInput, "output 을 쓸 수 없다: " + why);
    if (files.mode(output) == staged_write::Mode::Direct) throw Stop(kBadInput, "output 이 보통 파일이 아니다 — 쓴 뒤 되읽어 견주므로 파일이어야 한다: " + output);
    {
        std::FILE* f = std::fopen(tmp.c_str(), "wb");
        const bool ok = f && std::fwrite(text.data(), 1, text.size(), f) == text.size();
        if (f && std::fclose(f) != 0) throw Stop(kInternal, "산출을 쓰지 못했다: " + output);
        if (!ok) throw Stop(kInternal, "산출을 쓰지 못했다: " + output);
    }
    Side back;
    back.read(tmp, "낸 덱");
    std::vector<std::string> wrong;
    if (back.m.nodes.size() != deck.m.nodes.size() || back.m.elems.size() != deck.m.elems.size() || back.m.parts.size() != deck.m.parts.size())
        wrong.push_back("낸 덱의 절점 · 요소 · 파트 수가 원래 덱과 다르다");
    std::set<int> offNode, offStress, dup, flipped;
    for (const auto& n : deck.m.nodes) {
        const auto* b = back.m.node(n.id);
        const auto it = to.find(n.id);
        const V3 want = it == to.end() ? V3{{n.x, n.y, n.z}} : it->second;
        const double tol = it == to.end() ? 0.0 : 1e-8 * std::max(1.0, std::fabs(want[0]) + std::fabs(want[1]) + std::fabs(want[2]));
        if (!b || std::fabs(b->x - want[0]) > tol || std::fabs(b->y - want[1]) > tol || std::fabs(b->z - want[2]) > tol) offNode.insert(n.id);
    }
    std::map<int, std::vector<std::array<double, 6>>> now;
    for (const auto& b : stressBlocks(back.m.deck.lines, back.m.deck.fieldWidth, "낸 덱"))
        for (const auto& s : b.cards) {
            std::vector<std::array<double, 6>> v;
            stressOf(back.m.deck.lines, s, v);
            if (!now.emplace(s.eid, v).second) dup.insert(s.eid);
        }
    for (int eid : newStress) {
        const auto& s = stress.at(eid);
        std::vector<std::array<double, 6>> v;
        stressOf(*s.first, s.second, v);
        const auto it = now.find(eid);
        bool ok = it != now.end() && it->second.size() == v.size();
        for (size_t k = 0; ok && k < v.size(); ++k) {
            const auto want = pose.turn ? pose.stress(v[k]) : v[k];
            double big = 0;
            for (double x : want) big = std::max(big, std::fabs(x));
            for (size_t q = 0; q < 6; ++q) ok = ok && std::fabs(it->second[k][q] - want[q]) <= 1e-3 * big;
        }
        if (!ok) offStress.insert(eid);
    }
    const auto volume = [](const Side& s, size_t e) {
        std::vector<V3> p;
        for (int n : s.nodesOf(e)) if (const auto* a = s.m.node(n)) p.push_back({{a->x, a->y, a->z}});
        return cellVolume(p);
    };
    for (const auto& kv : deck.solid) {
        const auto b = back.solid.find(kv.first);
        if (b != back.solid.end() && volume(deck, kv.second) > 0 && volume(back, b->second) <= 0) flipped.insert(kv.first);
    }
    if (!offNode.empty()) wrong.push_back("되읽은 좌표가 옮긴 값과 다르다: 절점 " + some(offNode));
    if (!offStress.empty()) wrong.push_back("되읽은 응력이 옮긴 값과 0.1 % 넘게 다르다: 요소 " + some(offStress));
    if (!dup.empty()) wrong.push_back("초기응력이 두 벌인 요소가 있다: 요소 " + some(dup));
    if (!flipped.empty()) wrong.push_back("옮긴 뒤 부피가 0 이하로 뒤집힌 요소가 있다: 요소 " + some(flipped) + " (" + std::to_string(flipped.size()) + " 개)");

    size_t kept = 0;
    for (const auto& kv : now) kept += !newStress.count(kv.first);
    put(el, "written", jInt(static_cast<long long>(newStress.size())));
    put(el, "replaced", jInt(static_cast<long long>(replaced)));
    put(el, "kept_from_deck", jInt(static_cast<long long>(kept)));
    put(el, "by_reference_geometry", jInt(static_cast<long long>(refElems)));
    put(el, "stress_in_output", jInt(static_cast<long long>(now.size())));
    put(el, "deck_solids", jInt(static_cast<long long>(deck.solid.size())));
    put(el, "read_by_solver", jNull());
    put(rep, "elements", el);
    put(rep, "reference_rows", [&] { Json r = jObject(); put(r, "written", jInt(static_cast<long long>(refOut.size()))); put(r, "kept_from_deck", jInt(static_cast<long long>(refLeft))); return r; }());
    Json ps = jArray();
    for (const auto& kv : parts) {
        Json p = jObject();
        put(p, "pid", jInt(kv.first));
        put(p, "name", jText(kv.second.name));
        put(p, "method", kv.second.rigid ? jText("rigid") : jText(kv.second.refgeom ? "refgeom" : "stress"));
        put(p, "elements", jInt(static_cast<long long>(kv.second.elems.size())));
        put(p, "written", jInt(static_cast<long long>(kv.second.written)));
        put(p, "replaced", jInt(static_cast<long long>(kv.second.replaced)));
        put(p, "max_shift", jReal(kv.second.maxShift));
        ps.arr.push_back(p);
    }
    put(rep, "parts", ps);
    if (pose.move) {
        Json r = jObject(), m = jArray();
        for (int i = 0; i < 9; ++i) m.arr.push_back(jReal(pose.R[i / 3][i % 3]));
        put(r, "matrix", m);
        Json cc = jArray(), tt = jArray();
        for (size_t k = 0; k < 3; ++k) { cc.arr.push_back(jReal(pose.c[k])); tt.arr.push_back(jReal(pose.t[k])); }
        put(r, "center", cc);
        put(r, "translate", tt);
        put(r, "stress_turned", jBool(pose.turn));
        put(rep, "rotate", r);
    }
    Json ign = jObject();                                // 옮기지 않은 dynain 의 카드 — 두 번 정의되지 않게
    for (const auto& b : dyn.m.deck.blocks)
        if (b.keyword != "*KEYWORD" && b.keyword != "*INITIAL_STRESS_SOLID" && !foamref::isCard(b.keyword)) {
            const Json* was = ign.get(b.keyword);
            put(ign, b.keyword, jInt(static_cast<long long>(number(was, 0)) + static_cast<long long>(std::max<size_t>(b.items, 1))));
        }
    put(rep, "dynain_cards_not_copied", ign);
    if (!wrong.empty()) throw Stop(kSelfCheck, wrong);

    // ── 이력 ──
    const std::string manOut = manifestName(output);
    if (man.given) {
        const std::string was = man.state();
        if (was != "relaxed") warn("이력의 상태가 relaxed 가 아니라 " + (was.empty() ? "비어 있다" : was + " 다") + " — 이완 판정(relaxjudge)을 지나지 않은 상태를 옮겼다");
        man.stamp(kOp, "applied", {{"deck", model}, {"dynain", dynain}, {"reference", reference}});
        Json cnt = jObject();
        put(cnt, "written", jInt(static_cast<long long>(newStress.size() + refElems)));
        put(cnt, "in_deck", jInt(static_cast<long long>(now.size() + refElems)));
        put(cnt, "read_by_solver", jNull());
        put(man.root, "counts", cnt);
        // 관문(prestressgate)은 이력의 parts 에 있는 부품의 요소를 센다 — 옮긴 부품이 빠져 있으면 더하고, 지문도 그 부품들의 요소로 잰다
        Json listed = man.root.get("parts") && man.root.get("parts")->type == Json::Type::Array ? *man.root.get("parts") : jArray();
        for (const auto& kv : parts) {
            const Part& p = kv.second;
            const auto n = std::count_if(p.elems.begin(), p.elems.end(), [&](size_t e) { return cleared.count(deck.m.elems[e].id) > 0; });
            if (p.rigid || !n || man.part(kv.first)) continue;
            Json q = jObject();
            put(q, "pid", jInt(kv.first));
            put(q, "part_uid", jNull());
            put(q, "mid", jInt(deck.m.parts[kv.first].mid));
            put(q, "method", jText(p.refgeom ? "refgeom" : "stress"));
            put(q, "elements", jInt(static_cast<long long>(n)));
            listed.arr.push_back(q);
        }
        put(man.root, "parts", listed);
        std::map<int, bool> byRef;
        for (const auto& p : listed.arr) { const Json* how = p.get("method"); byRef[static_cast<int>(number(first(&p, {"pid"}), 0))] = how && how->type == Json::Type::String && how->s == "refgeom"; }
        std::set<int> refNodes, eids;
        for (const auto& r : foamref::rows(back.m.deck.lines, back.m.deck.fieldWidth).rows) refNodes.insert(r.nid);
        for (const auto& kv : deck.solid) {
            const auto how = byRef.find(deck.m.elems[kv.second].pid);
            if (how == byRef.end()) continue;
            const auto ns = deck.nodesOf(kv.second);
            if (how->second ? std::all_of(ns.begin(), ns.end(), [&](int n) { return refNodes.count(n) > 0; }) : now.count(kv.first) > 0) eids.insert(kv.first);
        }
        put(man.root, "mesh", meshPrint(KFileReader().readFileWithIncludes(tmp), eids));
        Json o = jArray(), mk = roleMark("deck", tmp);
        put(mk, "name", jText(Platform::getFilename(output)));
        o.arr.push_back(mk);
        put(man.root, "outputs", o);
        if (!files.writeText(manOut, dump(man.root), why)) throw Stop(kInternal, "이력을 쓰지 못했다: " + why);
        put(rep, "manifest", jText(Platform::getFilename(manOut)));
    }
    put(rep, "output", jText(Platform::getFilename(output)));
    if (!files.commit(output, why)) throw Stop(kInternal, "산출을 바꿔 넣지 못했다: " + why);
    if (man.given && !files.commit(manOut, why)) throw Stop(kInternal, "이력을 바꿔 넣지 못했다: " + why);

    console->println("[statetransfer] 응력을 옮긴 요소 " + std::to_string(newStress.size()) + " · 바꾼 옛 응력 " + std::to_string(replaced) + " · 기준 형상으로 간 요소 " + std::to_string(refElems));
    console->println("[statetransfer] 옮긴 절점 " + std::to_string(to.size()) + " (바꾼 줄 " + std::to_string(lines) + ") · 가장 큰 이동 " + e16(worst) + " · 표 밖이라 버린 요소 " + std::to_string(dynOther));
    console->println("[statetransfer] Done     -> " + output);
}

int body(const std::string& yaml, ConsoleOutput& console) {
    Job j;
    j.console = &console;
    j.config(yaml);                                      // 설정이 틀리면 아무것도 쓰지 않는다
    int code = kOk;
    std::vector<std::string> why;
    try {
        j.go();
    } catch (const Stop& s) {
        code = s.code;
        why = s.why;
    }
    j.files.discard(j.output);                           // 멈췄으면 덱 · 이력의 임시 파일을 버린다
    if (code != kOk) j.files.discardAll();
    if (code == kOk || code >= kMissing) j.writeReport(code == kOk ? "ok" : code == kSelfCheck ? "failed" : "refused", code, why);
    say(console, j.files.takeNotes(), kOp);
    if (code != kOk) throw Stop(code, why);
    console.println("[statetransfer] Report   -> " + j.report);
    return kOk;
}

}  // namespace

int runStateTransfer(const std::string& yamlFile, ConsoleOutput& console) { return relaxkit::run(kOp, console, body, yamlFile); }
