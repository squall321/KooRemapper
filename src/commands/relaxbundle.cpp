// 눌린 부품(core)과 그 이웃만 잘라 균형을 푸는 작은 덱(bundle.k)과 무엇을 넣고 뺐는지의 기록(bundle.json)을 낸다
//
// 왜 있나 (2026-12-27). 누른 응력은 부품마다 따로 셈한 값이라 이웃과 균형이 맞지 않는다. 전체 덱에서 풀면 오래 걸리고, 손으로 자르면 접촉이 빠지거나 받칠
// 것이 없는 부품이 날아간다. 그래서 자르는 일 · 안쪽 접촉을 세는 일 · 떼어 낸 자리를 붙드는 일 · 풀이 카드를 한 번에 한다.
//
// 차례 — 덱을 읽는다(인클루드를 펼치고 변수는 값으로) → core 에서 이웃을 한 겹씩 넓힌다(절점 · 구속 · TIED · 닿음) → 접촉마다 두 쪽이 다 안에 있는지 가른다
// → 떼어 낸 자리를 고정한다 → 무엇에도 붙지 않은 부품이 있으면 멈춘다(4) → 원래 줄을 남길 것만 남기고 풀이 카드를 더한다 → 되읽어 견준다.
#include "relaxbundle.h"

#include "cli/ConsoleOutput.h"
#include "commands/contact_helpers.h"
#include "commands/relax.h"
#include "commands/relax_kit.h"
#include "core/Mesh.h"
#include "core/Platform.h"
#include "export/ExportModel.h"
#include "export/ExportPhysics.h"
#include "parser/CardCut.h"
#include "parser/CardFields.h"
#include "parser/DeckNewline.h"
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"
#include "parser/FoamReference.h"
#include "parser/IdAllocator.h"
#include "parser/IdRefs.h"
#include "parser/IncludeClosure.h"
#include "parser/KFileReader.h"
#include "parser/MaterialIds.h"
#include "parser/NodeRefs.h"
#include "parser/OutputGuard.h"
#include "parser/PartCards.h"
#include "util/MidNodeOrder.h"
#include "util/StagedWrite.h"
#include "util/YamlComment.h"
#include "validation/ReferenceIntegrity.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <functional>
#include <map>
#include <numeric>
#include <set>
#include <unordered_map>
#include <unordered_set>

using namespace KooRemapper;
using namespace KooRemapper::relaxkit;
using solver_export::Family;
using solver_export::Model;
using Lines = std::vector<std::string>;
using V3 = std::array<double, 3>;
using Quad = std::array<int, 4>;
using SetKind = solver_export::Set::Kind;
namespace fs = std::filesystem;

namespace {

constexpr const char* kOp = "relaxbundle";
constexpr double kPi = 3.14159265358979323846;

bool starts(const std::string& s, const std::string& p) { return s.rfind(p, 0) == 0; }
bool has(const std::string& s, const std::string& p) { return s.find(p) != std::string::npos; }
V3 sub(const V3& a, const V3& b) { return {{a[0] - b[0], a[1] - b[1], a[2] - b[2]}}; }
double dot(const V3& a, const V3& b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
double norm(const V3& a) { return std::sqrt(dot(a, a)); }
V3 cross(const V3& a, const V3& b) { return {{a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]}}; }
std::string g(double v) { char b[32]; std::snprintf(b, sizeof(b), "%.4g", v); return b; }
std::string i10(long long v) { char b[32]; std::snprintf(b, sizeof(b), "%10lld", v); return b; }
// 덱에 있는 가장 큰 번호 위로 새 번호 하나 — 정수 상한을 넘으면 넘친 번호를 적지 않고 멈춘다
int above(int& top, const char* what) {
    if (top >= 2147483647) throw Stop(kRefused, ids::limitWhy(what, static_cast<long long>(top) + 1));
    return ++top;
}
std::string e10(double v) { char b[32]; std::snprintf(b, sizeof(b), "%10.3E", v); return b; }

template <class C> std::string some(const C& ids, size_t n = 10) {
    std::string s;
    size_t k = 0;
    for (int i : ids) {
        if (k++ == n) { s += " …"; break; }
        s += (s.empty() ? "" : " · ") + std::to_string(i);
    }
    return s;
}

struct Face { Quad n; V3 out; double area; };              // 겉면 하나 — out 은 바깥 법선(셸은 요소의 법선)
struct Touch { std::vector<Quad> f[2]; bool any() const { return !f[0].empty(); } };   // 두 파트(번호가 작은 쪽이 0)가 마주 닿는 면

struct Info {                                              // 덱의 파트 하나
    int pid = 0, mid = 0;
    std::string name;
    bool rigid = false;
    std::vector<size_t> elems;                             // Model::elems 의 차례
    std::vector<int> nodes;                                // 오름차순
    V3 lo{{1e300, 1e300, 1e300}}, hi{{-1e300, -1e300, -1e300}};
    double shell = 0, volume = 0;                          // 가장 두꺼운 셸 · 부피(셸은 넓이 × 두께)
    bool skinned = false;
    std::vector<Face> skin;
    double extent(size_t k) const { return hi[k] - lo[k]; }
    double thin() const { return std::max({std::min({extent(0), extent(1), extent(2)}), shell}); }
    double longest() const { return std::max({extent(0), extent(1), extent(2)}); }
};

struct Con {                                               // 원래 덱의 접촉 하나
    const ct_Existing::One* e = nullptr;
    std::string action, why, type;                         // kept · slid · dropped, 까닭, 묶음에서의 형
    std::set<int> in[2];                                   // 두 쪽의 파트 가운데 묶음 안의 것
    int interface = 0;                                     // rcforc 에 나오는 번호
};

struct Tie {                                               // 강체 구속 하나 — CNRB · 강체에 붙은 절점 · 강체끼리
    enum Kind { Cnrb, Extra, Bodies } kind = Cnrb;
    size_t kw = 0;
    std::vector<size_t> rows;
    int pid = 0, other = 0, sid = 0;
    std::vector<int> nodes;
};

struct Job {
    ConsoleOutput* console = nullptr;
    Conf c;
    std::string model, dir, outK, outJ;
    std::set<int> core, exclude, installCids;
    std::vector<std::string> initialFiles;
    int rings = 1;
    bool touching = true, fixFar = true, implicit = true, asSliding = true;
    double gapTol = -1, relaxTime = -1, damping = 0.995, tolerance = 1e-4, friction = 0.2;

    Model m;
    Mesh mesh;
    ct_Existing ex;
    int fw = 8;
    std::map<int, Info> info;
    std::unordered_map<int, std::vector<int>> at;          // 절점 → 그것을 쓰는 파트
    std::map<int, std::set<int>> bound;                    // 파트 → 절점 · 구속 · TIED 로 이어진 파트
    std::map<std::pair<int, int>, Touch> touched;
    std::vector<Tie> ties;
    std::map<int, int> ring;                               // 묶음의 파트 → 몇 겹(0 = core)
    std::vector<Con> cons;
    std::unordered_set<int> used;                          // 묶음의 요소가 쓰는 절점
    std::map<Family, std::unordered_set<int>> eids;        // 묶음의 요소 번호
    std::set<int> held, heldShared, heldCut, heldOuter;    // 고정한 절점 — 전체 · 나누던 자리 · 잘린 구속 · 바깥면
    std::set<int> heldRigid, outerHeld;                    // 고정한 강체 파트 · 바깥면을 고정한 파트
    std::vector<char> keep;                                // 원래 줄을 그대로 남기나
    std::map<size_t, Lines> instead;                       // 그 줄 자리에 대신 적을 줄
    std::map<std::pair<int, int>, bool> want;              // (세트 종류, SID) — 넣어야 하는 세트. 값은 요소가 없는 절점도 지키나
    std::map<std::string, std::pair<long long, std::string>> dropped;
    size_t spcRows = 0, stressCards = 0, refRows = 0;
    int nextSet = 0, nextContact = 0, nextCurve = 0;

    Json rep = jObject();
    std::vector<std::string> warned;
    Json assumed = jArray();
    staged_write::StagedFiles files;

    const Lines& L() const { return m.deck.lines; }
    void warn(const std::string& s) { warned.push_back(s); console->warning(std::string("[") + kOp + "] " + s); }
    void assume(const std::string& field, const std::string& used, const std::string& why, const std::string& effect) {
        Json a = jObject();
        put(a, "field", jText(field));
        put(a, "used", jText(used));
        put(a, "why", jText(why));
        put(a, "effect", jText(effect));
        assumed.arr.push_back(a);
    }
    void drop(const std::string& kw, long long n, const std::string& why) { auto& d = dropped[kw]; d.first += n; d.second = why; }
    bool inside(int pid) const { return ring.count(pid) > 0; }
    std::string who(int pid) const { const auto it = info.find(pid); return "PID " + std::to_string(pid) + (it == info.end() || it->second.name.empty() ? "" : " (" + it->second.name + ")"); }
    V3 xyz(int n) const { const auto* a = m.node(n); return a ? V3{{a->x, a->y, a->z}} : V3{{0, 0, 0}}; }

    void config(const std::string& yaml);
    void read();
    const std::vector<Face>& skin(int pid);
    double thick(int pid);
    void pickGap();
    bool overlaps(const Quad& a, const Quad& b) const;
    const Touch& near(int a, int b);
    void readTies();
    void grow();
    void sortContacts();
    void hold();
    void holdOuter(int pid);
    void floating();
    void takeBlocks();
    void takeTies();
    void takeInitial(const Lines& X, int w, std::vector<char>& mark, const std::string& what);
    void slide(Con& k);
    void rigidFix();
    Lines setLines(SetKind kind, int sid, bool freeNodes);
    Lines ownCards(const std::string& text) const;
    Json estimate(double& end, double& half, double& dt, bool& tooLong);
    std::string solveCards(Json& solve);
    void writeReport(int code, const std::vector<std::string>& why);
    void go();
};

void Job::config(const std::string& yaml) {
    c.load(kOp, yaml);
    c.only("", {"model", "core", "neighbors", "fix_far_boundary", "solver", "relax_time", "damping", "tolerance", "contact", "initial", "output"});
    c.only("neighbors", {"rings", "touching", "gap", "exclude"});
    c.only("contact", {"tied_install", "install_cids", "friction"});
    model = c.file("model");
    dir = c.file("output");
    if (model.empty()) throw Stop(kBadInput, "model: 이 필요하다 — 누른 전체 덱");
    if (dir.empty()) throw Stop(kBadInput, "output: 이 필요하다 — 묶음을 담을 폴더");
    core = c.ids("core");
    if (core.empty()) throw Stop(kBadInput, "core: 가 필요하다 — 눌린 부품의 번호");
    exclude = c.ids("neighbors.exclude");
    for (int p : exclude) if (core.count(p)) throw Stop(kBadInput, "PID " + std::to_string(p) + " 가 core 와 neighbors.exclude 에 함께 있다");
    rings = c.integer("neighbors.rings", 1);
    if (rings < 0 || rings > 20) throw Stop(kBadInput, "neighbors.rings 는 0 ~ 20 이어야 한다");
    touching = c.flag("neighbors.touching", true);
    if (const std::string v = c.text("neighbors.gap", "auto"); v != "auto" && !((gapTol = c.real("neighbors.gap", 0)) > 0)) throw Stop(kBadInput, "neighbors.gap 은 auto 이거나 0 보다 큰 길이여야 한다");
    fixFar = c.flag("fix_far_boundary", true);
    const std::string s = c.text("solver", "implicit"), t = c.text("contact.tied_install", "as_sliding"), r = c.text("relax_time", "auto");
    if (s != "implicit" && s != "explicit") throw Stop(kBadInput, "solver 는 implicit 또는 explicit 이어야 한다: " + s);
    if (t != "as_sliding" && t != "keep") throw Stop(kBadInput, "contact.tied_install 은 as_sliding 또는 keep 이어야 한다: " + t);
    implicit = s == "implicit";
    asSliding = t == "as_sliding";
    if (r != "auto" && !((relaxTime = c.real("relax_time", 0)) > 0)) throw Stop(kBadInput, "relax_time 은 auto 이거나 0 보다 큰 초여야 한다");
    damping = c.real("damping", damping);
    if (!(damping > 0 && damping <= 0.995)) throw Stop(kBadInput, "damping 은 0 보다 크고 0.995 이하여야 한다 — 1 에 가까우면 가라앉지 않고 무너진다: " + g(damping));
    tolerance = c.real("tolerance", tolerance);
    if (!(tolerance > 0 && tolerance < 1)) throw Stop(kBadInput, "tolerance 는 0 과 1 사이여야 한다");
    friction = c.real("contact.friction", friction);
    if (!(friction >= 0)) throw Stop(kBadInput, "contact.friction 은 0 이상이어야 한다");
    installCids = c.ids("contact.install_cids");
    if (const Json* v = c.at("initial")) {
        const auto one = [&](const Json& x) {
            if (x.type != Json::Type::String) throw Stop(kBadInput, "initial 은 파일 이름이나 그 목록이어야 한다");
            initialFiles.push_back(yamlResolvePath(deckscan::dirOf(c.path), x.s));
        };
        if (v->type == Json::Type::Array) for (const auto& x : v->arr) one(x); else one(*v);
    }
    while (dir.size() > 1 && (dir.back() == '/' || dir.back() == '\\')) dir.pop_back();
    outK = deckscan::joinPath(dir, "bundle.k");
    outJ = deckscan::joinPath(dir, "bundle.json");
    std::vector<output_guard::Input> reads = output_guard::configAndModel(yaml, model);
    for (const auto& f : initialFiles) reads.push_back({f, "initial"});
    std::string why;
    if (output_guard::findClash({outK, outJ}, reads, why)) throw Stop(kBadInput, why);
    std::error_code ec;
    if (fs::exists(dir, ec) && !fs::is_directory(dir, ec)) throw Stop(kBadInput, "output 은 폴더여야 하는데 파일이 있다: " + dir);
}

void Job::read() {
    std::string why;
    if (!solver_export::buildModel(model, m, why, true)) throw Stop(kBadInput, "model 을 읽지 못했다: " + model + " — " + why);
    fw = m.deck.fieldWidth;
    mesh = KFileReader().readFileWithIncludes(model);
    if (const std::string w = midorder::tet10OrderWarning(mesh); !w.empty()) warn(w);
    ex = ct_existingContacts(L(), include_closure::Closure{}, {}, {}, mesh, false);

    std::set<int> rigids = rigidMids(L());
    for (const auto& kv : m.parts) {
        Info& p = info[kv.first];
        p.pid = kv.first;
        p.mid = kv.second.mid;
        p.name = cards::trim(kv.second.title);
        p.rigid = rigids.count(p.mid) > 0;
    }
    for (size_t k = 0; k < m.elems.size(); ++k) {
        const auto& e = m.elems[k];
        if (e.pid <= 0) continue;                          // 질량 · 플롯
        Info& p = info[e.pid];
        p.pid = e.pid;
        p.elems.push_back(k);
        for (int q = 0; q < e.n; ++q) if (const int n = m.nodesOf(e)[q]; n > 0) p.nodes.push_back(n);
        if (e.family == Family::Shell) {
            std::array<double, 4> t{};
            if (m.shellThicknessOf(static_cast<uint32_t>(k), t)) p.shell = std::max(p.shell, *std::max_element(t.begin(), t.end()));
        } else if (e.family == Family::Solid || e.family == Family::TShell) p.volume += std::fabs(solver_export::signedVolume(m, e));
    }
    for (auto& kv : info) {
        Info& p = kv.second;
        std::sort(p.nodes.begin(), p.nodes.end());
        p.nodes.erase(std::unique(p.nodes.begin(), p.nodes.end()), p.nodes.end());
        for (int n : p.nodes) {
            at[n].push_back(p.pid);
            const V3 x = xyz(n);
            for (size_t k = 0; k < 3; ++k) { p.lo[k] = std::min(p.lo[k], x[k]); p.hi[k] = std::max(p.hi[k], x[k]); }
        }
    }
    std::set<int> none;
    for (int p : core) if (!info.count(p) || info.at(p).elems.empty()) none.insert(p);
    if (!none.empty()) throw Stop(kMissing, "core 에 적은 부품의 요소가 model 에 없다: PID " + some(none));
    for (const auto& kv : at)
        for (size_t i = 0; i < kv.second.size(); ++i)
            for (size_t j = i + 1; j < kv.second.size(); ++j) { bound[kv.second[i]].insert(kv.second[j]); bound[kv.second[j]].insert(kv.second[i]); }
    for (const auto& e : ex.contacts)
        if (e.tied && e.pids[0].size() == 1 && e.pids[1].size() == 1) { bound[*e.pids[0].begin()].insert(*e.pids[1].begin()); bound[*e.pids[1].begin()].insert(*e.pids[0].begin()); }
    for (const auto& s : m.sets) nextSet = std::max(nextSet, s.id);
    nextSet = std::max(nextSet, ct_findMaxSetId(ex.sets));
    nextContact = std::max(ct_findMaxContactId(L()), static_cast<int>(ex.contacts.size()));
    for (const auto& b : m.deck.blocks)                     // 새 곡선 번호 — 곡선 · 표 · 함수가 번호를 나눠 쓰므로 첫 칸의 가장 큰 수 위로
        if (starts(b.keyword, "*DEFINE_"))
            for (size_t i = b.begin + 1; i < b.end; ++i) {
                int v = 0;
                if (const auto f = cardcut::cut(L()[i], keywordFieldWidth(L()[b.begin], fw) >= 20 ? 20 : 10).f; !f.empty() && cards::toInt(f[0], v)) nextCurve = std::max(nextCurve, v);
            }
}

const std::vector<Face>& Job::skin(int pid) {
    Info& p = info.at(pid);
    if (p.skinned) return p.skin;
    p.skinned = true;
    const auto add = [&](std::vector<int> n) {
        if (n.size() < 3) return;
        const V3 a = xyz(n[0]), b = xyz(n[1]), d = xyz(n[2]);
        V3 v = n.size() == 3 ? cross(sub(b, a), sub(d, a)) : cross(sub(d, a), sub(xyz(n[3]), b));
        const double len = norm(v);
        if (!(len > 0)) return;
        for (double& x : v) x /= len;
        p.skin.push_back({{{n[0], n[1], n[2], n.size() == 3 ? n[2] : n[3]}}, v, 0.5 * len});
    };
    std::map<Quad, std::pair<int, std::vector<int>>> seen;
    for (size_t k : p.elems) {
        const auto& e = m.elems[k];
        const int* n = m.nodesOf(e);
        if (e.family == Family::Shell) { add(std::vector<int>(n, n + solver_export::shapeCorners(e.shape))); continue; }
        if (e.family != Family::Solid && e.family != Family::TShell) continue;
        for (const auto& f : solver_export::shapeFaces(e.shape)) {
            std::vector<int> q;
            for (int i : f) q.push_back(n[i]);
            Quad key{{q[0], q[1], q[2], q.back()}};
            auto& s = seen[topo::faceKey(key)];
            ++s.first;
            s.second = std::move(q);
        }
    }
    for (auto& kv : seen) if (kv.second.first == 1) add(std::move(kv.second.second));
    return p.skin;
}

// 부품의 두께 — 상자를 채운 덩어리는 가장 얇은 변, 휜 판은 2 V / 겉넓이, 셸은 그 두께
double Job::thick(int pid) {
    const Info& p = info.at(pid);
    if (p.shell > 0) return p.shell;
    if (p.volume > 0.9 * p.extent(0) * p.extent(1) * p.extent(2)) return std::min({p.extent(0), p.extent(1), p.extent(2)});
    double a = 0;
    for (const auto& f : skin(pid)) a += f.area;
    return a > 0 ? 2 * p.volume / a : 0.0;
}

// 닿았다고 보는 틈 — 얇은 층(테이프) 너머의 부품까지 닿은 것으로 세지 않게, 눌린 부품 둘레의 가장 얇은 층의 0.3 배를 넘지 않는다
void Job::pickGap() {
    const bool given = gapTol > 0;
    double thinnest = 1e300;
    if (!given) {
        constexpr double most = 0.05;
        for (const auto& kv : info) {
            const Info& p = kv.second;
            if (p.elems.empty()) continue;
            const bool by = std::any_of(core.begin(), core.end(), [&](int q) {
                const Info& o = info.at(q);
                for (size_t k = 0; k < 3; ++k) if (p.lo[k] > o.hi[k] + most || o.lo[k] > p.hi[k] + most) return false;
                return true;
            });
            if (const double t = by ? thick(kv.first) : 0; t > 0) thinnest = std::min(thinnest, t);
        }
        gapTol = std::min(most, 0.3 * thinnest);
    }
    Json t = jObject();
    put(t, "gap_mm", jReal(gapTol));
    put(t, "from", jText(given ? "config" : "auto"));
    put(t, "thinnest_layer_mm", jReal(thinnest < 1e299 ? thinnest : std::nan("")));
    put(rep, "touch", t);
}

// 두 면이 넓이로 겹치나 — 첫 면의 평면에 내려 둘째 면을 첫 면의 변으로 자른 넓이로 본다. 모서리만 맞댄 옆 부품은 받쳐 주지 못한다
bool Job::overlaps(const Quad& a, const Quad& b) const {
    const auto pts = [&](const Quad& q) { std::vector<V3> v; for (size_t k = 0; k < (q[2] == q[3] ? 3u : 4u); ++k) v.push_back(xyz(q[k])); return v; };
    const std::vector<V3> A = pts(a);
    std::vector<V3> B = pts(b);
    const auto twice = [](const std::vector<V3>& p, V3& n) { n = {{0, 0, 0}}; for (size_t k = 1; k + 1 < p.size(); ++k) { const V3 c = cross(sub(p[k], p[0]), sub(p[k + 1], p[0])); for (size_t q = 0; q < 3; ++q) n[q] += c[q]; } return norm(n); };
    V3 n{}, m2{};
    const double sa = twice(A, n), sb = twice(B, m2);
    if (!(sa > 0) || !(sb > 0)) return false;
    for (double& x : n) x /= sa;
    for (V3& p : B) { const double d = dot(sub(p, A[0]), n); for (size_t k = 0; k < 3; ++k) p[k] -= d * n[k]; }
    for (size_t e = 0; e < A.size() && !B.empty(); ++e) {
        const V3 in = cross(n, sub(A[(e + 1) % A.size()], A[e]));
        std::vector<V3> cut;
        for (size_t k = 0; k < B.size(); ++k) {
            const V3 &p = B[k], &q = B[(k + 1) % B.size()];
            const double dp = dot(sub(p, A[e]), in), dq = dot(sub(q, A[e]), in);
            if (dp >= 0) cut.push_back(p);
            if ((dp > 0 && dq < 0) || (dp < 0 && dq > 0)) { const double t = dp / (dp - dq); cut.push_back({{p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]), p[2] + t * (q[2] - p[2])}}); }
        }
        B = std::move(cut);
    }
    return B.size() > 2 && twice(B, m2) > 0.01 * std::min(sa, sb);
}

const Touch& Job::near(int a, int b) {
    const int lo = std::min(a, b), hi = std::max(a, b);
    const auto [it, fresh] = touched.try_emplace({lo, hi});
    if (!fresh || lo == hi) return it->second;
    const Info* p[2] = {&info.at(lo), &info.at(hi)};
    const double tol = gapTol + 0.5 * (p[0]->shell + p[1]->shell);
    for (size_t k = 0; k < 3; ++k) if (p[0]->lo[k] > p[1]->hi[k] + tol || p[1]->lo[k] > p[0]->hi[k] + tol) return it->second;
    std::vector<Quad> f[2];                                // 서로의 상자 가까이에 있는 면만
    for (int s = 0; s < 2; ++s)
        for (const auto& x : skin(s ? hi : lo)) {
            V3 a0{{1e300, 1e300, 1e300}}, a1{{-1e300, -1e300, -1e300}};
            for (int n : x.n) { const V3 v = xyz(n); for (size_t k = 0; k < 3; ++k) { a0[k] = std::min(a0[k], v[k]); a1[k] = std::max(a1[k], v[k]); } }
            bool ok = true;
            for (size_t k = 0; k < 3; ++k) ok = ok && a0[k] <= p[1 - s]->hi[k] + tol && a1[k] >= p[1 - s]->lo[k] - tol;
            if (ok) f[s].push_back(x.n);
        }
    if (f[0].empty() || f[1].empty()) return it->second;
    std::set<int> hit[2];
    for (const auto& x : ct_detectContacting(f[0], f[1], mesh, lo, hi, tol, 45.0))
        if (overlaps(f[0][static_cast<size_t>(x.faceA)], f[1][static_cast<size_t>(x.faceB)])) { hit[0].insert(x.faceA); hit[1].insert(x.faceB); }
    for (int s = 0; s < 2; ++s) for (int i : hit[s]) it->second.f[s].push_back(f[s][static_cast<size_t>(i)]);
    return it->second;
}

// 강체 구속 — 절점을 묶어 부품을 잇는다. 카드 묶음의 줄 수는 Vol_I *CONSTRAINED_NODAL_RIGID_BODY · _EXTRA_NODES · _RIGID_BODIES
void Job::readTies() {
    std::map<int, const solver_export::Set*> nodeSets;
    for (const auto& s : m.sets) if (s.kind == SetKind::Node) nodeSets[s.id] = &s;
    for (const auto& b : cardcut::blocks(L())) {
        const bool cnrb = starts(b.kw, "*CONSTRAINED_NODAL_RIGID_BODY"), extra = starts(b.kw, "*CONSTRAINED_EXTRA_NODES_"), bodies = b.kw == "*CONSTRAINED_RIGID_BODIES";
        if (!cnrb && !extra && !bodies) continue;
        const int w = keywordFieldWidth(L()[b.kwLine], fw) >= 20 ? 20 : 10;
        const size_t title = has(b.kw, "_TITLE") ? 1 : 0;
        size_t per = title + 1 + (has(b.kw, "_SPC") ? 1 : 0);
        if (has(b.kw, "_INERTIA")) per = std::max(per, b.data.size());   // 관성 꼴은 길이가 칸에 따라 달라 블록을 하나로 본다
        for (size_t r = 0; r + per <= b.data.size(); r += per) {
            Tie t;
            t.kind = cnrb ? Tie::Cnrb : extra ? Tie::Extra : Tie::Bodies;
            t.kw = b.kwLine;
            for (size_t k = r; k < r + per; ++k) t.rows.push_back(b.data[k]);
            const auto f = cardcut::cut(L()[b.data[r + title]], w).f;
            const auto id = [&](size_t k) { int v = 0; return k < f.size() && cards::toInt(f[k], v) ? v : 0; };
            t.pid = id(0);
            if (cnrb) t.sid = id(2) ? id(2) : t.pid;
            else if (extra && has(b.kw, "_SET")) t.sid = id(1);
            else if (extra) t.nodes = {id(1)};
            else t.other = id(1);
            if (t.sid) {
                const auto s = nodeSets.find(t.sid);
                if (s == nodeSets.end() || !s->second->resolved) throw Stop(kRefused, b.kw + " 의 절점 세트 " + std::to_string(t.sid) + " 의 멤버를 읽지 못했다 — 무엇을 묶는지 모르고 자를 수 없다");
                t.nodes = s->second->ids;
            }
            std::set<int> ps;
            if (t.kind != Tie::Cnrb) ps.insert(t.pid);
            if (t.other) ps.insert(t.other);
            for (int n : t.nodes) if (const auto a = at.find(n); a != at.end()) ps.insert(a->second.begin(), a->second.end());
            for (int x : ps) for (int y : ps) if (x != y) bound[x].insert(y);
            ties.push_back(std::move(t));
        }
    }
}

void Job::grow() {
    for (int p : core) ring[p] = 0;
    std::set<int> left;
    for (int r = 1; r <= rings; ++r) {
        std::vector<int> front, fresh;
        for (const auto& kv : ring) if (kv.second == r - 1) front.push_back(kv.first);
        for (const auto& kv : info) {
            const int q = kv.first;
            if (ring.count(q) || kv.second.elems.empty()) continue;
            bool on = false;
            for (int p : front) if (!on) on = (bound.count(p) && bound[p].count(q)) || (touching && near(p, q).any());
            if (on && exclude.count(q)) { left.insert(q); continue; }
            if (on) fresh.push_back(q);
        }
        for (int q : fresh) ring[q] = r;
        if (fresh.empty()) break;
    }
    if (!left.empty()) warn("이웃인데 neighbors.exclude 로 뺀 부품: PID " + some(left));
    for (const auto& kv : ring) {
        const auto& p = info.at(kv.first);
        if (m.parts.count(kv.first) && m.parts.at(kv.first).joinedNodes) throw Stop(kRefused, who(kv.first) + " 는 같은 자리 절점을 나눠 가진 페리다이나믹스 파트다 — 묶음으로 자르지 못한다. neighbors.exclude 로 뺀다");
        used.insert(p.nodes.begin(), p.nodes.end());
        for (size_t e : p.elems) {
            eids[m.elems[e].family].insert(m.elems[e].id);
            if (const auto n3 = m.beamNode3.find(static_cast<uint32_t>(e)); n3 != m.beamNode3.end() && n3->second > 0) used.insert(n3->second);
        }
    }
}

void Job::sortContacts() {
    for (const auto& e : ex.contacts) {
        Con k;
        k.e = &e;
        k.type = e.def.type;
        const bool single = e.pids[0] == e.pids[1];
        for (int s = 0; s < 2; ++s) for (int p : e.pids[s]) if (inside(p)) k.in[s].insert(p);
        const std::string name = "접촉 [" + std::to_string(e.def.index) + "] " + e.def.fullKeyword + (e.def.idCid ? " (CID " + std::to_string(e.def.idCid) + ")" : "");
        for (int s = 0; s < 2; ++s)
            if (e.pids[s].empty() && (!k.in[1 - s].empty() || e.pids[1 - s].empty()))
                throw Stop(kRefused, name + " 의 " + (s ? "둘째" : "첫") + " 면이 어느 파트인지 풀지 못했다 — 안쪽 접촉이면 빠뜨리게 되므로 멈춘다" + (ex.unread.empty() ? "" : ". " + ex.unread));
        const bool both = !k.in[0].empty() && !k.in[1].empty() && !(single && k.in[0].size() == 1 && e.pids[0].size() > 1);
        if (!both) {
            k.action = "dropped";
            const bool none = k.in[0].empty() && k.in[1].empty();
            k.why = none ? "두 쪽 모두 묶음 밖이다" : single ? "묶음 안에는 한 부품뿐이다" : "한쪽이 묶음 밖이다";
        } else {
            k.action = "kept";
            k.interface = e.def.idCid ? e.def.idCid : above(nextContact, "접촉 번호");
            const std::string t = cards::upper(e.def.type);
            const bool bonded = has(t, "TIED") || has(t, "TIEBREAK");
            if (bonded && asSliding) {
                size_t install = 0, other = 0;
                bool any = false;
                const auto count = [&](bool needTouch) {
                    install = other = 0;
                    for (int a : k.in[0]) for (int b : k.in[1])
                        if (a != b && (!needTouch || near(a, b).any())) { any = true; ++((core.count(a) != core.count(b)) ? install : other); }
                };
                count(true);
                if (!any) count(false);
                bool yes = install > 0;
                if (!installCids.empty()) yes = e.def.idCid && installCids.count(e.def.idCid);
                else if (install && other)
                    throw Stop(kRefused, name + " 가 눌러 넣으며 붙는 짝(core 와 이웃)과 처음부터 붙어 있던 짝을 함께 묶는다 — 어느 쪽인지 정할 수 없다. 접촉을 나누거나 contact.install_cids 에 풀어 둘 접촉의 CID 를 적는다");
                if (yes) k.action = "slid";
            }
        }
        cons.push_back(std::move(k));
    }
    for (int cid : installCids)
        if (std::none_of(cons.begin(), cons.end(), [&](const Con& k) { return k.e->def.idCid == cid && k.action == "slid"; }))
            throw Stop(kMissing, "contact.install_cids 의 " + std::to_string(cid) + " 가 묶음 안의 묶는 접촉(TIED · TIEBREAK)에 없다");
}

// 가장 바깥 겹의 부품 하나 — 안쪽과 닿는 면의 반대쪽 겉을 고정한다
void Job::holdOuter(int pid) {
    const Info& p = info.at(pid);
    if (p.rigid) { heldRigid.insert(pid); return; }
    std::set<Quad> inner;
    for (const auto& kv : ring) {
        if (kv.first == pid || kv.second >= ring.at(pid)) continue;
        const Touch& t = near(pid, kv.first);
        for (const auto& f : t.f[pid < kv.first ? 0 : 1]) inner.insert(topo::faceKey(f));
    }
    const auto sharedNode = [&](int n) { for (int q : at.at(n)) if (q != pid && ring.count(q) && ring.at(q) < ring.at(pid)) return true; return false; };
    const auto& all = skin(pid);
    V3 in{{0, 0, 0}};
    bool shell = true, any = false;
    for (size_t k : p.elems) shell = shell && m.elems[k].family == Family::Shell;
    std::vector<char> isIn(all.size(), 0);
    for (size_t i = 0; i < all.size(); ++i) {
        isIn[i] = inner.count(topo::faceKey(all[i].n)) || std::all_of(all[i].n.begin(), all[i].n.end(), sharedNode);
        if (!isIn[i]) continue;
        any = true;
        for (size_t k = 0; k < 3; ++k) in[k] += all[i].area * all[i].out[k];
    }
    std::set<int> pick;
    const auto take = [&](const Face& f) { pick.insert(f.n.begin(), f.n.end()); };
    if (!any || all.empty()) pick.insert(p.nodes.begin(), p.nodes.end());        // 안쪽과 닿는 면을 모른다(구속으로만 이어졌다 · 보) — 통째로 붙든다
    else if (shell) {
        std::set<int> touchedNodes;
        for (size_t i = 0; i < all.size(); ++i) if (isIn[i]) touchedNodes.insert(all[i].n.begin(), all[i].n.end());
        for (const auto& f : all) for (int n : f.n) if (!touchedNodes.count(n)) pick.insert(n);
        if (pick.empty()) {                                                        // 셸 전체가 닿아 있다 — 둘레를 붙든다
            std::map<std::pair<int, int>, int> edge;
            for (const auto& f : all) for (size_t k = 0; k < 4; ++k) if (const int a = f.n[k], b = f.n[(k + 1) % 4]; a != b) ++edge[{std::min(a, b), std::max(a, b)}];
            for (const auto& e : edge) if (e.second == 1) { pick.insert(e.first.first); pick.insert(e.first.second); }
        }
    } else {
        const double len = norm(in);
        for (size_t i = 0; i < all.size(); ++i) if (!isIn[i] && len > 0 && dot(all[i].out, in) < -0.7 * len) take(all[i]);
        if (pick.empty()) for (size_t i = 0; i < all.size(); ++i) if (!isIn[i]) take(all[i]);   // 안쪽을 감싼 부품 — 닿지 않는 겉 전부
    }
    for (int n : pick) {
        const auto& ps = at.at(n);
        if (std::none_of(ps.begin(), ps.end(), [&](int q) { return core.count(q) > 0 || (info.at(q).rigid && inside(q)); })) heldOuter.insert(n);
    }
    outerHeld.insert(pid);
}

void Job::hold() {
    // 잘린 자리 — 묶음 밖의 부품과 절점을 나누던 곳, 밖의 부품까지 묶던 강체 구속
    const auto rigidNode = [&](int n) { const auto& ps = at.at(n); return std::any_of(ps.begin(), ps.end(), [&](int q) { return info.at(q).rigid && inside(q); }); };
    std::set<int> rigidCut;
    for (int n : used) {
        const auto a = at.find(n);
        if (a == at.end() || std::all_of(a->second.begin(), a->second.end(), [&](int q) { return inside(q); })) continue;
        if (rigidNode(n)) { for (int q : a->second) if (inside(q) && info.at(q).rigid) rigidCut.insert(q); }
        else heldShared.insert(n);
    }
    for (const auto& t : ties) {
        std::set<int> in;
        bool out = false;
        for (int n : t.nodes) { if (used.count(n)) in.insert(n); else out = out || at.count(n) > 0; }
        const bool cut = t.kind == Tie::Cnrb ? out && !in.empty() : t.kind == Tie::Extra ? !inside(t.pid) && !in.empty() : inside(t.pid) != inside(t.other);
        if (!cut) continue;
        if (t.kind == Tie::Bodies) rigidCut.insert(inside(t.pid) ? t.pid : t.other);
        for (int n : in) { if (at.count(n) && rigidNode(n)) { for (int q : at.at(n)) if (info.at(q).rigid && inside(q)) rigidCut.insert(q); } else heldCut.insert(n); }
    }
    if (!fixFar) {
        if (!heldShared.empty() || !heldCut.empty() || !rigidCut.empty()) warn("떼어 낸 자리를 고정하지 않았다(fix_far_boundary: false) — 절점 " + std::to_string(heldShared.size() + heldCut.size()) + " 개 · 강체 " + std::to_string(rigidCut.size()) + " 개가 풀려 있다");
        heldShared.clear();
        heldCut.clear();
        return;
    }
    heldRigid = rigidCut;
    int last = 0;
    for (const auto& kv : ring) last = std::max(last, kv.second);
    if (last > 0) for (const auto& kv : ring) if (kv.second == last) holdOuter(kv.first);
    for (const auto* s : {&heldShared, &heldCut, &heldOuter}) held.insert(s->begin(), s->end());
}

// 부품마다 무엇에 붙어 있나를 센다 — 하나도 없으면 풀이에서 날아간다
void Job::floating() {
    std::map<int, std::set<int>> to;                        // 0 = 고정
    std::set<std::pair<int, int>> covered;
    for (const auto& k : cons) {
        if (k.action == "dropped") continue;
        const bool one = k.e->tied && k.in[0].size() == 1 && k.in[1].size() == 1;
        for (int a : k.in[0]) for (int b : k.in[1]) if (a != b && (one || near(a, b).any())) { to[a].insert(b); to[b].insert(a); covered.insert({std::min(a, b), std::max(a, b)}); }
    }
    for (const auto& kv : ring) {
        const int p = kv.first;
        if (bound.count(p)) for (int q : bound[p]) if (inside(q)) {
            bool really = false;                            // 절점 · 구속으로 이어졌나(TIED 는 위에서 셌다)
            for (int n : info.at(p).nodes) if (const auto& ps = at.at(n); std::find(ps.begin(), ps.end(), q) != ps.end()) { really = true; break; }
            if (really) { to[p].insert(q); to[q].insert(p); covered.insert({std::min(p, q), std::max(p, q)}); }
        }
        if (heldRigid.count(p)) to[p].insert(0);
        for (int n : info.at(p).nodes) if (held.count(n)) { to[p].insert(0); break; }
    }
    for (const auto& t : ties) {
        std::set<int> ps;
        if (t.kind != Tie::Cnrb && inside(t.pid)) ps.insert(t.pid);
        if (t.other && inside(t.other)) ps.insert(t.other);
        for (int n : t.nodes) if (used.count(n)) if (const auto a = at.find(n); a != at.end()) for (int q : a->second) if (inside(q)) ps.insert(q);
        for (int a : ps) for (int b : ps) if (a != b) to[a].insert(b);
    }
    std::unordered_map<int, int> spc;
    for (const auto& f : m.nodeFix) if (f.tc) spc[f.node] = 1;
    for (const auto& b : cardcut::blocks(L())) {
        if (!starts(b.kw, "*BOUNDARY_SPC_NODE") && !starts(b.kw, "*BOUNDARY_SPC_SET")) continue;
        const int w = keywordFieldWidth(L()[b.kwLine], fw) >= 20 ? 20 : 10;
        const size_t per = 1 + (has(b.kw, "_ID") ? 1 : 0) + (has(b.kw, "_BIRTH_DEATH") ? 1 : 0);
        for (size_t r = 0; r + per <= b.data.size(); r += per) {
            int id = 0;
            const auto f = cardcut::cut(L()[b.data[r + (has(b.kw, "_ID") ? 1 : 0)]], w).f;
            if (f.empty() || !cards::toInt(f[0], id)) continue;
            if (starts(b.kw, "*BOUNDARY_SPC_NODE")) spc[id] = 1;
            else for (const auto& s : m.sets) if (s.kind == SetKind::Node && s.id == id) for (int n : s.ids) spc[n] = 1;
        }
    }
    for (const auto& kv : ring) for (int n : info.at(kv.first).nodes) if (spc.count(n)) { to[kv.first].insert(0); break; }

    std::string bare;
    size_t n = 0;
    for (const auto& kv : touched)
        if (inside(kv.first.first) && inside(kv.first.second) && kv.second.any() && !covered.count(kv.first) && n++ < 8) bare += (bare.empty() ? "" : " · ") + std::to_string(kv.first.first) + "-" + std::to_string(kv.first.second);
    if (n) warn("닿아 있는데 원래 덱에 접촉이 없는 짝이 " + std::to_string(n) + " 개 있다(PID " + bare + (n > 8 ? " …" : "") + ") — 서로 뚫고 지나간다");

    std::vector<std::string> no;
    for (const auto& kv : ring) if (!to.count(kv.first) || to[kv.first].empty()) no.push_back(who(kv.first));
    if (!no.empty()) {
        std::string s;
        for (const auto& n : no) s += (s.empty() ? "" : " · ") + n;
        throw Stop(kRefused, "무엇에도 묶이거나 닿거나 고정되지 않은 부품이 있다 — 풀면 날아간다: " + s + ". 받치는 부품을 넣거나(neighbors.rings · core) 접촉을 더하고, 틈이 " + g(gapTol) + " 보다 크면 neighbors.gap 을 늘린다");
    }
    std::set<int> grounded{0};
    std::vector<int> stack;
    for (const auto& kv : to) if (kv.second.count(0)) { grounded.insert(kv.first); stack.push_back(kv.first); }
    while (!stack.empty()) {
        const int p = stack.back();
        stack.pop_back();
        for (int q : to[p]) if (q && grounded.insert(q).second) stack.push_back(q);
    }
    std::string loose;
    for (const auto& kv : ring) if (!grounded.count(kv.first)) loose += (loose.empty() ? "" : " · ") + who(kv.first);
    if (!loose.empty()) {
        const std::string s = "서로는 이어져 있지만 고정된 자리에 이어지지 않은 덩어리가 있다: " + loose;
        if (fixFar) throw Stop(kRefused, s + " — 통째로 떠다닌다");
        warn(s);
    }
}

// 보통 폭으로 지은 새 카드를 덱의 폭으로
Lines Job::ownCards(const std::string& text) const {
    Lines out;
    for (size_t a = 0, b = 0; (b = text.find('\n', a)) != std::string::npos; a = b + 1) out.push_back(text.substr(a, b - a));
    widenGeneratedCards(out, fw);
    return out;
}

// 세트 하나를 묶음에 남은 것만으로 — 같은 번호로 적는다. 목록 꼴이면 머리 줄을 지키고, 다른 꼴(_GENERAL · _ADD · _GENERATE …)은 푼 목록으로 적는다
Lines Job::setLines(SetKind kind, int sid, bool freeNodes) {
    const solver_export::Set* s = nullptr;
    for (const auto& x : m.sets) if (x.kind == kind && x.id == sid) s = &x;
    static const std::map<SetKind, std::pair<const char*, const char*>> names{{SetKind::Node, {"*SET_NODE", "절점"}}, {SetKind::Part, {"*SET_PART", "파트"}}, {SetKind::Segment, {"*SET_SEGMENT", "세그먼트"}},
        {SetKind::Shell, {"*SET_SHELL", "셸"}}, {SetKind::Solid, {"*SET_SOLID", "솔리드"}}, {SetKind::TShell, {"*SET_TSHELL", "두께 셸"}}};
    const auto nm = names.find(kind);
    if (!s || nm == names.end() || !s->resolved)
        throw Stop(kRefused, std::string(nm == names.end() ? "" : nm->second.second) + " 세트 " + std::to_string(sid) + " 의 멤버를 읽지 못했다" + (s && !s->why.empty() ? " — " + s->why : "") + ". 묶음에 남길 것을 가를 수 없다");
    const auto fine = [&](int id) {
        if (kind == SetKind::Part) return inside(id);
        if (kind == SetKind::Node) return used.count(id) > 0 || (freeNodes && !at.count(id) && m.node(id));
        const Family f = kind == SetKind::Shell ? Family::Shell : kind == SetKind::Solid ? Family::Solid : Family::TShell;
        return eids[f].count(id) > 0;
    };
    const auto faceIn = [&](const Quad& q) { return std::all_of(q.begin(), q.end(), [&](int n) { return n <= 0 || used.count(n) > 0; }); };
    std::vector<int> ids;
    for (int id : s->ids) if (fine(id)) ids.push_back(id);
    std::vector<Quad> segs;
    for (const auto& q : s->segments) if (faceIn(q)) segs.push_back(q);
    const bool all = ids.size() == s->ids.size() && segs.size() == s->segments.size();
    if (ids.empty() && segs.empty()) return {};

    const auto& b = m.deck.blocks[static_cast<size_t>(s->blocks.front())];
    std::string tail = b.keyword.substr(std::min(b.keyword.size(), std::string(nm->second.first).size()));
    const bool titled = has(tail, "_TITLE"), list = s->blocks.size() == 1 && starts(b.keyword, nm->second.first) && (tail.empty() || tail == "_TITLE" || tail == "_LIST" || tail == "_LIST_TITLE");
    Lines out;
    if (list && all) { out.assign(L().begin() + static_cast<std::ptrdiff_t>(b.begin), L().begin() + static_cast<std::ptrdiff_t>(b.end)); return out; }
    int w = fw >= 20 ? 20 : 10;
    const auto cell = [&](int v) { const std::string t = std::to_string(v); return std::string(static_cast<size_t>(w) > t.size() ? static_cast<size_t>(w) - t.size() : 0, ' ') + t; };
    if (list) {
        w = keywordFieldWidth(L()[b.begin], fw) >= 20 ? 20 : 10;
        std::vector<size_t> data;
        for (size_t i = b.begin + 1; i < b.end; ++i) if (!cardcut::isCommentLine(L()[i])) data.push_back(i);
        out.push_back(L()[b.begin]);
        for (size_t i = 0; i < std::min(data.size(), size_t{titled ? 2u : 1u}); ++i) out.push_back(L()[data[i]]);
        if (kind == SetKind::Segment) {
            for (size_t i = titled ? 2 : 1; i < data.size(); ++i) {
                const auto f = cardcut::cut(L()[data[i]], w).f;
                Quad q{{0, 0, 0, 0}};
                for (size_t k = 0; k < 4 && k < f.size(); ++k) cards::toInt(f[k], q[k]);
                if (q[0] > 0 && faceIn(q)) out.push_back(L()[data[i]]);
            }
            return out;
        }
    } else {
        out.push_back(std::string(nm->second.first) + (kind == SetKind::Segment ? "" : "_LIST"));
        out.push_back(cell(sid));
    }
    for (const auto& q : segs) out.push_back(cell(q[0]) + cell(q[1]) + cell(q[2]) + cell(q[3]));
    for (size_t i = 0; i < ids.size(); ++i) { if (i % 8 == 0) out.emplace_back(); out.back() += cell(ids[i]); }
    return out;
}

// 묶는 접촉(TIED · TIEBREAK)을 일반 접촉으로 — 면 · 상자는 그대로, 마찰만 준다. Card 3 과 선택 카드는 기본값이다
void Job::slide(Con& k) {
    const ContactDef& d = k.e->def;
    ContactDef n;
    n.type = k.type = d.sstyp == 4 ? "AUTOMATIC_NODES_TO_SURFACE" : "AUTOMATIC_SURFACE_TO_SURFACE";
    n.cid = k.interface;
    n.title = d.idTitle.empty() ? "from " + d.type : d.idTitle;
    n.ssid = d.ssid; n.msid = d.msid; n.sstyp = d.sstyp; n.mstyp = d.mstyp; n.sboxid = d.sboxid; n.mboxid = d.mboxid;
    n.fs = n.fd = d.fs > 0 ? d.fs : friction;
    if (!(d.fs > 0)) assume("contacts[" + std::to_string(k.interface) + "].friction", g(friction), "묶는 접촉에는 마찰 계수가 없다. 재었으면 contact.friction 에 적는다", "풀 때만 쓴다. 실제보다 크면 덜 미끄러져 덜 풀린다");
    Lines out = ownCards("$ relaxbundle: " + d.fullKeyword + " -> sliding while relaxing\n" + ct_generateContact(n));
    instead[static_cast<size_t>(d.startLine)] = std::move(out);
}

void Job::takeInitial(const Lines& X, int w, std::vector<char>& mark, const std::string& what) {
    const auto sc = idrefs::find(X, w, [](idrefs::Axis a, int) { return a == idrefs::Axis::Elem; });
    std::map<size_t, std::vector<const idrefs::Ref*>> cards;     // 키워드 줄 → 요소마다의 Card 1
    for (const auto& r : sc.refs) cards[r.kwLine].push_back(&r);
    for (const auto& b : cardcut::blocks(X)) {
        size_t end = b.kwLine + 1;
        while (end < X.size() && !deckscan::isKeywordLine(X[end])) ++end;
        const Family f = b.kw == "*INITIAL_STRESS_SOLID" ? Family::Solid : b.kw == "*INITIAL_STRESS_SHELL" ? Family::Shell : Family::TShell;
        if (b.kw == "*INITIAL_STRESS_SOLID" || b.kw == "*INITIAL_STRESS_SHELL" || b.kw == "*INITIAL_STRESS_TSHELL") {
            const auto it = cards.find(b.kwLine);
            if (it == cards.end() && !b.data.empty()) throw Stop(kRefused, what + " 의 " + b.kw + " 카드를 요소마다 가르지 못했다 — 초기응력을 빠뜨린 채 풀지 않도록 멈춘다");
            if (it == cards.end()) continue;
            for (size_t i = 0; i < it->second.size(); ++i) {
                if (!eids[f].count(it->second[i]->value)) continue;
                const size_t to = i + 1 < it->second.size() ? it->second[i + 1]->line : end;
                for (size_t q = it->second[i]->line; q < to; ++q) mark[q] = 1;
                mark[b.kwLine] = 1;
                ++stressCards;
            }
        } else if (starts(b.kw, "*INITIAL_STRESS_") && has(b.kw, "_SET")) throw Stop(kRefused, what + " 에 세트로 적은 초기응력(" + b.kw + ")이 있다 — 요소마다 적은 카드로 풀어 주십시오");
        else if (foamref::isCard(b.kw) && has(b.kw, "_RAMP") && !b.data.empty()) mark[b.data[0]] = 2;   // 걸음 수 줄 — 남는 줄이 있을 때만
    }
    for (const auto& r : foamref::rows(X, w).rows) if (used.count(r.nid)) {
        mark[r.line] = 1;
        ++refRows;
        size_t k = r.line;
        while (k > 0 && !deckscan::isKeywordLine(X[k])) { if (mark[k] == 2) mark[k] = 1; --k; }
        mark[k] = 1;
    }
    for (char& x : mark) if (x == 2) x = 0;
}

void Job::takeTies() {
    for (const auto& t : ties) {
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L()[t.kw]));
        size_t in = 0, out = 0;
        for (int n : t.nodes) { in += used.count(n) > 0; out += !used.count(n) && at.count(n); }
        bool ok = t.kind == Tie::Cnrb ? in > 0 && out == 0 : t.kind == Tie::Extra ? inside(t.pid) && (in > 0 || out == 0) : inside(t.pid) && inside(t.other);
        if (t.kind == Tie::Extra && !t.sid && out) ok = false;
        if (!ok) {
            const bool cut = t.kind == Tie::Bodies ? inside(t.pid) != inside(t.other) : in > 0;
            drop(kw, 1, cut ? "묶음 밖의 것과 함께 묶던 구속이다 — 남은 쪽을 고정했다" : "묶음 밖이다");
            continue;
        }
        keep[t.kw] = 1;
        for (size_t r = t.rows.front(); r <= t.rows.back(); ++r) keep[r] = 1;
        if (t.sid) want[{static_cast<int>(SetKind::Node), t.sid}] = true;
    }
}

void Job::rigidFix() {
    if (heldRigid.empty()) return;
    const auto scan = matids::scan(L());
    const auto parts = part_cards::parts(L(), fw);
    std::map<int, std::set<int>> byMid, others;
    for (const auto& kv : ring) (heldRigid.count(kv.first) ? byMid : others)[info.at(kv.first).mid].insert(kv.first);
    int newMid = matids::maxId(L());
    for (const auto& kv : byMid) {
        const auto d = scan.defs.find(kv.first);
        if (d == scan.defs.end()) continue;
        const auto& b = scan.blocks[d->second.front().first];
        const size_t at_ = d->second.front().second, end = at_ + 1 < b.sets.size() ? b.sets[at_ + 1].first : b.end;
        const auto& s = b.sets[at_];
        std::vector<size_t> data;                             // 빈 셋째 카드도 카드다
        for (size_t i = s.card1; i < end && data.size() < 3; ++i) if (!cardcut::isCommentLine(L()[i])) data.push_back(i);
        if (data.size() < 2) throw Stop(kRefused, "강체 재질 " + std::to_string(kv.first) + " 의 카드가 하나뿐이다 — 떼어 낸 강체를 고정할 수 없다");
        const int w = b.width >= 20 ? 20 : 10;
        const std::string pad(static_cast<size_t>(w - 10), ' '), fixed = pad + "       1.0" + pad + i10(7) + pad + i10(7);   // CMO 1 · CON1 7 · CON2 7 — 병진과 회전을 모두 붙든다
        if (!others.count(kv.first)) { instead[data[1]] = {fixed}; keep[data[1]] = 0; continue; }
        above(newMid, "재질 번호");                           // 다른 부품도 쓰는 재질이다 — 한 벌을 베껴 고정한다
        std::string head = L()[data[0]];
        cardcut::setField(head, w, 0, std::to_string(newMid));
        Lines copy{L()[b.keyword]};
        for (size_t i = s.first; i < s.card1; ++i) if (!cardcut::isCommentLine(L()[i])) copy.push_back(L()[i]);
        copy.push_back(head);
        copy.push_back(fixed);
        copy.push_back(data.size() > 2 ? L()[data[2]] : std::string());
        const size_t kw = b.keyword;
        Lines& where = instead[kw];
        if (where.empty()) where.push_back(L()[kw]);
        where.insert(where.begin(), copy.begin(), copy.end());
        for (const auto& p : parts) if (kv.second.count(p.pid)) {
            std::string line = L()[p.card];
            cardcut::setField(line, keywordFieldWidth(L()[p.kwLine], fw) >= 20 ? 20 : 10, 2, std::to_string(newMid));
            instead[p.card] = {line};
            keep[p.card] = 0;
        }
    }
}

void Job::takeBlocks() {
    const auto raw = [&](size_t a, size_t b) { for (size_t i = a; i < b; ++i) keep[i] = 1; };
    for (const auto& p : part_cards::parts(L(), fw)) if (inside(p.pid)) { keep[p.kwLine] = 1; raw(p.title, p.last + 1); }
    for (size_t k = 0; k < m.elems.size(); ++k) {
        const auto& e = m.elems[k];
        if (e.pid > 0 ? !inside(e.pid) : e.family != Family::Mass || !used.count(m.nodesOf(e)[0])) continue;
        const auto& at_ = m.cards[k];
        if (at_.line < 0 || e.block < 0) throw Stop(kRefused, "요소 " + std::to_string(e.id) + " 의 카드가 덱의 어디인지 알지 못한다");
        keep[m.deck.blocks[static_cast<size_t>(e.block)].begin] = 1;
        size_t i = static_cast<size_t>(at_.line);
        for (int n = 0; n < at_.lines && i < L().size(); ++i) { keep[i] = 1; n += !cardcut::isCommentLine(L()[i]); }
    }
    static const std::set<std::string> controls{"*CONTROL_CONTACT", "*CONTROL_SHELL", "*CONTROL_SOLID", "*CONTROL_HOURGLASS", "*CONTROL_ACCURACY", "*CONTROL_BULK_VISCOSITY",
                                                 "*CONTROL_ENERGY", "*CONTROL_UNITS", "*CONTROL_TIMESTEP", "*CONTROL_OUTPUT"};
    std::set<std::string> odd;
    for (const auto& b : m.deck.blocks) {
        const std::string& kw = b.keyword;
        if (b.begin >= b.end || kw == "*KEYWORD" || kw == "*END" || kw == "*TITLE" || kw == "*COMMENT" || starts(kw, "*PART") || kw == "*NODE" || starts(kw, "*SET_") || starts(kw, "*CONTACT_")) continue;
        const long long n = static_cast<long long>(std::max<size_t>(b.items, 1));
        if (starts(kw, "*PARAMETER")) { if (m.deck.parametersLeft) raw(b.begin, b.end); continue; }
        if (starts(kw, "*DEFINE_") && !starts(kw, "*DEFINE_ELEMENT_DEATH")) { raw(b.begin, b.end); continue; }
        if (starts(kw, "*MAT_ADD_THERMAL") || starts(kw, "*MAT_THERMAL")) { drop(kw, n, "열은 풀지 않는다"); continue; }
        if (starts(kw, "*MAT") || starts(kw, "*EOS") || starts(kw, "*SECTION_") || starts(kw, "*HOURGLASS") || controls.count(kw)) { raw(b.begin, b.end); continue; }
        if (starts(kw, "*ELEMENT_")) { if (!b.items) { drop(kw, n, "묶음에 옮기는 법을 정하지 않은 요소다"); odd.insert(kw); } continue; }
        if (starts(kw, "*CONSTRAINED_NODAL_RIGID_BODY") || starts(kw, "*CONSTRAINED_EXTRA_NODES_") || kw == "*CONSTRAINED_RIGID_BODIES") continue;   // takeTies
        if (kw == "*INITIAL_STRESS_SOLID" || kw == "*INITIAL_STRESS_SHELL" || kw == "*INITIAL_STRESS_TSHELL" || foamref::isCard(kw)) continue;               // takeInitial
        if (starts(kw, "*BOUNDARY_SPC_NODE") || starts(kw, "*BOUNDARY_SPC_SET")) {
            const int w = keywordFieldWidth(L()[b.begin], fw) >= 20 ? 20 : 10;
            const size_t id = has(kw, "_ID") ? 1 : 0, per = 1 + id + (has(kw, "_BIRTH_DEATH") ? 1 : 0);
            std::vector<size_t> data;
            for (size_t i = b.begin + 1; i < b.end; ++i) if (!cardcut::isCommentLine(L()[i])) data.push_back(i);
            for (size_t r = 0; r + per <= data.size(); r += per) {
                int v = 0;
                const auto f = cardcut::cut(L()[data[r + id]], w).f;
                if (f.empty() || !cards::toInt(f[0], v) || v <= 0) continue;
                const bool set = starts(kw, "*BOUNDARY_SPC_SET");
                if (set ? setLines(SetKind::Node, v, false).empty() : !used.count(v)) continue;
                if (set) want.emplace(std::make_pair(static_cast<int>(SetKind::Node), v), false);
                keep[b.begin] = 1;
                raw(data[r], data[r + per - 1] + 1);
                ++spcRows;
            }
            continue;
        }
        if (starts(kw, "*LOAD_") || starts(kw, "*RIGIDWALL") || starts(kw, "*INITIAL_VELOCITY") || starts(kw, "*BOUNDARY_PRESCRIBED")) drop(kw, n, "이완에는 하중 · 속도 · 바닥이 없다");
        else if (starts(kw, "*DAMPING")) drop(kw, n, "감쇠는 풀이가 따로 정한다");
        else if (starts(kw, "*DATABASE")) drop(kw, n, "출력은 판정에 맞춰 새로 적는다");
        else if (starts(kw, "*CONTROL")) drop(kw, n, "풀이 설정은 새로 적는다");
        else { drop(kw, n, "묶음에 옮기는 법을 정하지 않은 카드다"); odd.insert(kw); }
    }
    if (!odd.empty()) {
        std::string s;
        for (const auto& k : odd) s += (s.empty() ? "" : " · ") + k;
        warn("묶음에 옮기지 않은 카드가 있다 — 안쪽 부품에 걸린 것이면 손으로 더한다: " + s);
    }
}

// 얼마나 풀려야 하나 — 부품마다 가장 느린 움직임(굽힘 + 받치는 층의 강성)의 ω² 에서 이완 시간을 어림한다
Json Job::estimate(double& end, double& half, double& dt, bool& tooLong) {
    const auto phys = solver_export::readPhysics(m);
    const auto elastic = [&](int pid, double& ro, double& e, double& nu) {   // 시험 곡선으로 준 고무 · 폼은 곡선의 처음 기울기, 점탄성은 순간 탄성, 나머지는 카드의 값
        const int mid = info.at(pid).mid;
        const auto s = phys.small.find(mid);
        const auto l = phys.laws.find(mid);
        const auto k = m.materials.find(mid);
        if (s != phys.small.end()) { ro = s->second.as.ro; e = s->second.as.e; nu = s->second.as.pr; }
        else if (l != phys.laws.end()) { ro = l->second.ro; e = l->second.e; nu = l->second.nu; }
        else if (k != m.materials.end()) { ro = k->second.ro; e = k->second.e; nu = k->second.pr; }
        nu = std::min(std::max(nu, 0.0), 0.49);
        return ro > 0 && e > 0;
    };
    dt = 1e300;
    Json rows = jArray();
    double slow = 1e300;
    int slowPid = 0;
    std::set<int> blind;
    for (const auto& kv : ring) {
        const Info& p = info.at(kv.first);
        if (p.rigid) continue;
        double ro = 0, e = 0, nu = 0;
        if (!elastic(kv.first, ro, e, nu)) { blind.insert(kv.first); continue; }
        for (size_t i : p.elems) {                            // 안정 시간 증분
            const auto& x = m.elems[i];
            const int* n = m.nodesOf(x);
            double big = 0, vol = 0, c2 = 0;
            const auto area = [&](const std::vector<int>& f) { const V3 a = xyz(n[f[0]]), b = xyz(n[f[1]]), d = xyz(n[f[2]]); return 0.5 * norm(f.size() == 3 ? cross(sub(b, a), sub(d, a)) : cross(sub(d, a), sub(xyz(n[f[3]]), b))); };
            if (x.family == Family::Solid || x.family == Family::TShell) {
                for (const auto& f : solver_export::shapeFaces(x.shape)) big = std::max(big, area(f));
                vol = std::fabs(solver_export::signedVolume(m, x)) * (solver_export::shapeCorners(x.shape) == 4 ? 3 : 1);
                c2 = e * (1 - nu) / ((1 + nu) * (1 - 2 * nu) * ro);
            } else if (x.family == Family::Shell) {
                std::vector<int> f(static_cast<size_t>(solver_export::shapeCorners(x.shape)));
                std::iota(f.begin(), f.end(), 0);
                vol = area(f);
                for (size_t q = 0; q < f.size(); ++q) big = std::max(big, norm(sub(xyz(n[f[q]]), xyz(n[f[(q + 1) % f.size()]]))));
                c2 = e / ((1 - nu * nu) * ro);
            }
            if (big > 0 && c2 > 0) dt = std::min(dt, 0.9 * vol / big / std::sqrt(c2));
        }
        const double h = thick(kv.first), len = p.longest();
        if (!(h > 0) || !(len > 0)) continue;
        // 받쳐진 몫 — 이웃과 닿거나 절점을 나누는 겉면의 넓이 ÷ 한쪽 겉의 넓이
        double plan = p.volume / h, on = 0, support = 0;
        std::set<Quad> lying;
        const auto& all = skin(kv.first);
        if (p.shell > 0) { plan = 0; for (const auto& f : all) plan += f.area; }
        for (const auto& q : ring) {
            if (q.first == kv.first) continue;
            const Touch& t = near(kv.first, q.first);
            std::set<Quad> mine;
            for (const auto& f : t.f[kv.first < q.first ? 0 : 1]) mine.insert(topo::faceKey(f));
            double a = 0, r2 = 0, e2 = 0, n2 = 0;
            for (const auto& f : all) {
                const Quad key = topo::faceKey(f.n);
                if (!mine.count(key) && !std::all_of(f.n.begin(), f.n.end(), [&](int n) { const auto& ps = at.at(n); return std::find(ps.begin(), ps.end(), q.first) != ps.end(); })) continue;
                a += f.area;
                if (lying.insert(key).second) on += f.area;
            }
            const double h2 = a > 0 ? thick(q.first) : 0;
            if (h2 > 0 && elastic(q.first, r2, e2, n2)) support += std::min(1.0, a / plan) * e2 / h2;
        }
        const double held_ = plan > 0 ? std::min(1.0, on / plan) : 0, root = e * h * h / (12 * (1 - nu * nu) * ro);
        const bool lies = held_ >= 0.95;                      // 다 받쳐진 층은 판 전체가 굽고, 일부만 받쳐진 것은 나머지가 외팔보로 굽는다
        const double span = lies ? len : len * (1 - held_), bend = (lies ? 500.564 : 12.362) * root / (span * span * span * span);
        support = lies ? support / (ro * h) : 0;
        const bool counted = !outerHeld.count(kv.first);     // 바깥면을 고정한 부품은 굽지 않는다
        if (counted && bend + support < slow) { slow = bend + support; slowPid = kv.first; }
        Json r = jObject();
        put(r, "pid", jInt(kv.first));
        put(r, "thickness_mm", jReal(h));
        put(r, "length_mm", jReal(len));
        put(r, "density", jReal(ro));
        put(r, "young", jReal(e));
        put(r, "poisson", jReal(nu));
        put(r, "supported_share", jReal(held_));
        put(r, "omega2_bending", jReal(bend));
        put(r, "omega2_support", jReal(support));
        put(r, "counted", jBool(counted));
        rows.arr.push_back(r);
    }
    for (const auto& b : cardcut::blocks(L())) if (b.kw == "*CONTROL_TIMESTEP" && !b.data.empty()) {   // 덱이 정한 질량 스케일링의 시간 증분(DT2MS)
        const auto f = cardcut::cut(L()[b.data[0]], keywordFieldWidth(L()[b.kwLine], fw) >= 20 ? 20 : 10).f;
        double sf = 0.9, ms = 0;
        if (f.size() > 1 && !f[1].empty()) { cards::wholeReal(f[1], sf); if (!(sf > 0)) sf = 0.9; }
        if (f.size() > 4 && !f[4].empty()) cards::wholeReal(f[4], ms);
        if (std::fabs(ms) > 0) dt = std::max(dt, sf * std::fabs(ms));
    }
    Json j = jObject();
    put(j, "formula", jText("omega2 = k E h^2 / (12 (1 - nu^2) rho L^4) + sum(share E_support / h_support) / (rho h); fully supported layer: k = 500.564, L = length; "
                            "partly supported: k = 12.362 (cantilever), L = unsupported length, no support term; tau = max((1 - damping) / (omega2 dt), 2 dt / (1 - damping)); relax_time = 5 tau"));
    if (!blind.empty()) { put(j, "without_elastic_values", jList(std::vector<int>(blind.begin(), blind.end()))); warn("재료 카드에서 밀도 · 탄성 계수를 읽지 못해 풀리는 시간의 어림에서 뺀 부품: PID " + some(blind)); }
    tooLong = false;
    end = half = 0;
    if (slowPid && dt < 1e299) {
        const double tau = std::max((1 - damping) / (slow * dt), 2 * dt / (1 - damping)), steps = 5 * tau / dt;
        end = 5 * tau;
        half = kPi / std::sqrt(slow);
        tooLong = steps > 1e6;
        put(j, "time_step", jReal(dt));
        put(j, "slowest_pid", jInt(slowPid));
        put(j, "omega2", jReal(slow));
        put(j, "tau", jReal(tau));
        put(j, "relax_time", jReal(end));
        put(j, "steps", jReal(std::ceil(steps)));
    }
    put(j, "parts", rows);
    return j;
}

std::string Job::solveCards(Json& solve) {
    double need = 0, half = 0, dt = 0;
    bool tooLong = false;
    const Json est = estimate(need, half, dt, tooLong);
    std::string s;
    double end = 0, every = 0;
    put(solve, "solver", jText(implicit ? "implicit" : "explicit"));
    if (implicit) {
        end = relaxTime > 0 ? relaxTime : 1.0;
        const double out = 0.5 * end;                        // 안정화 스프링은 절반에서 걷는다 — 뒤의 절반은 스프링 없이 균형인지 보는 구간이다
        if (nextCurve >= 999999999)                          // DTMAX 는 곡선을 음수로 가리킨다 — 열 자리 번호면 부호까지 11 자라 열 칸을 넘친다
            throw Stop(kRefused, "곡선 번호 " + std::to_string(nextCurve) + " 위로는 새 곡선을 낼 수 없다 — *CONTROL_IMPLICIT_AUTO 의 DTMAX 가 음수로 가리키므로 999999999 까지다. 덱의 곡선 번호를 낮춘 뒤 다시 돌린다");
        const int lc = ++nextCurve;
        every = end / 100;
        s += "*CONTROL_TERMINATION\n" + e10(end) + "\n";
        s += "*CONTROL_IMPLICIT_GENERAL\n$   IMFLAG       DT0    IMFORM      NSBS       IGS\n" + i10(1) + e10(0.01 * end) + i10(2) + i10(1) + i10(2) + "\n";
        s += "*CONTROL_IMPLICIT_AUTO\n$    IAUTO    ITEOPT    ITEWIN     DTMIN     DTMAX\n" + i10(1) + i10(11) + i10(5) + e10(1e-5 * end) + i10(-lc) + "\n";
        s += "*CONTROL_IMPLICIT_SOLUTION\n$   NSOLVR    ILIMIT    MAXREF     DCTOL     ECTOL     RCTOL     LSTOL    ABSTOL\n" + i10(12) + i10(11) + i10(15) + e10(1e-3) + e10(1e-2) + e10(1e10) + e10(0.9) + e10(1e-10) + "\n";
        s += "*CONTROL_IMPLICIT_STABILIZATION\n$      IAS     SCALE    TSTART      TEND\n" + i10(1) + e10(1) + e10(0) + e10(out) + "\n";
        char row[64];
        s += "*DEFINE_CURVE\n$ relaxbundle: largest implicit step; the solver lands on every abscissa\n" + i10(lc) + "\n";
        for (double t : {0.0, out, end}) { std::snprintf(row, sizeof(row), "%20.9E%20.9E\n", t, 0.04 * end); s += row; }
        put(solve, "end_time", jReal(end));
        put(solve, "stabilization_until", jReal(out));
    } else {
        if (relaxTime < 0 && !(need > 0)) throw Stop(kRefused, "풀리는 시간을 어림하지 못했다 — 움직일 수 있는 부품의 밀도 · 탄성 계수를 읽지 못했다. relax_time 을 초로 적거나 solver: implicit 으로 푼다");
        if (relaxTime < 0 && tooLong)
            throw Stop(kRefused, "명시적으로는 너무 오래 걸린다 — 가장 느린 부품(" + who(static_cast<int>(number(est.get("slowest_pid"), 0))) + ")이 풀리는 데 " + g(need) + " 초, 약 " + g(need / dt) + " 걸음이다(한도 1e6). solver: implicit 으로 풀거나 relax_time 을 초로 적는다");
        const double drterm = relaxTime > 0 ? relaxTime : need, follow = std::max(1e-5, half > 0 ? std::min(half, drterm / 20) : drterm / 20);
        const double steps = dt < 1e299 ? drterm / dt : 0;
        const int check = std::max(50, std::min(5000, static_cast<int>(steps / 200)));
        if (relaxTime > 0 && need > 0 && relaxTime < need) {
            const double part = 1 - std::exp(-5 * relaxTime / need);
            warn("relax_time " + g(relaxTime) + " 초는 어림한 " + g(need) + " 초보다 짧다 — 가장 느린 움직임이 약 " + g(100 * part) + " % 만 풀린다");
        }
        std::string dr = relax_generateCards(2, "explicit", drterm, check, tolerance, damping, 0, 0, 0, false);
        const size_t at_ = dr.rfind("         1");             // IDRFLG 1 → -1: 이완하면서 이력도 낸다
        if (at_ == std::string::npos) throw Stop(kInternal, "이완 카드의 꼴이 바뀌었다");
        dr.replace(at_, 10, "        -1");
        every = drterm / 200;
        end = follow;
        s += "*CONTROL_TERMINATION\n" + e10(follow) + "\n" + dr;
        put(solve, "relax_time", jReal(drterm));
        put(solve, "relax_time_from", jText(relaxTime > 0 ? "config" : "estimate"));
        put(solve, "damping", jReal(damping));
        put(solve, "tolerance", jReal(tolerance));
        put(solve, "check_every_steps", jInt(check));
        put(solve, "follow_time", jReal(follow));
        put(solve, "follow_covers_half_period", jBool(half > 0 && follow >= half));
    }
    put(solve, "estimate", est);

    std::vector<int> watch;                                   // nodout 에 낼 절점 — core 부품마다 고르게 열여섯
    for (int p : core) { const auto& n = info.at(p).nodes; const size_t k = std::min<size_t>(16, n.size()); for (size_t i = 0; i < k; ++i) watch.push_back(n[i * (n.size() - 1) / std::max<size_t>(1, k - 1)]); }
    std::sort(watch.begin(), watch.end());
    watch.erase(std::unique(watch.begin(), watch.end()), watch.end());
    for (const char* k : {"GLSTAT", "MATSUM", "RCFORC", "NODOUT"}) s += std::string("*DATABASE_") + k + "\n" + e10(every) + i10(3) + "\n";   // BINARY 3 — 글로도 낸다
    s += "*DATABASE_BINARY_D3PLOT\n" + e10(implicit ? end / 10 : end) + "\n*DATABASE_HISTORY_NODE\n";
    for (size_t i = 0; i < watch.size(); ++i) s += i10(watch[i]) + (i % 8 == 7 || i + 1 == watch.size() ? "\n" : "");
    const int all = above(nextSet, "세트 번호");
    std::vector<int> ps;
    for (const auto& kv : ring) ps.push_back(kv.first);
    s += "$ relaxbundle: every part of the bundle\n*SET_PART_LIST\n" + i10(all) + "\n";
    for (size_t i = 0; i < ps.size(); ++i) s += i10(ps[i]) + (i % 8 == 7 || i + 1 == ps.size() ? "\n" : "");
    s += "*INTERFACE_SPRINGBACK_LSDYNA\n$     PSID      NSHV     FTYPE\n" + i10(all) + i10(100) + i10(0) + "\n";
    put(solve, "output_interval", jReal(every));
    put(solve, "dynain_part_set", jInt(all));
    put(solve, "history_nodes", jInt(static_cast<long long>(watch.size())));
    return s;
}

void Job::writeReport(int code, const std::vector<std::string>& why) {
    Json r = jObject(), w = jArray(), ws = jArray(), n = jArray(), ds = jArray();
    put(r, "schema", jText("relaxbundle/1"));
    put(r, "made_by", jText(versionText()));
    put(r, "status", jText(code == kOk ? "ok" : code == kSelfCheck ? "failed" : "refused"));
    put(r, "exit", jInt(code));
    for (const auto& s : why) w.arr.push_back(jText(s));
    put(r, "reasons", w);
    for (const auto& kv : rep.obj) put(r, kv.first, kv.second);
    for (const auto& kv : dropped) {
        Json d = jObject();
        put(d, "keyword", jText(kv.first));
        put(d, "count", jInt(kv.second.first));
        put(d, "why", jText(kv.second.second));
        ds.arr.push_back(d);
    }
    put(r, "dropped", ds);
    for (const auto& s : warned) ws.arr.push_back(jText(s));
    put(r, "warnings", ws);
    put(r, "assumptions", assumed);
    n.arr.push_back(jText("이 묶음을 LS-DYNA 로 돌려 보지 못했다 — 풀이 카드는 설명서(R16)의 카드 표를 따랐다"));
    n.arr.push_back(jText("솔리드의 초기응력을 솔버가 그 값으로 받아들이는지는 재지 못했다 — 첫 상태의 응력을 덱의 값과 견주십시오"));
    if (!implicit) n.arr.push_back(jText("IDRFLG -1 일 때 이완 동안의 이력이 글 파일에도 나오는지는 확인하지 못했다 — 나오지 않으면 relaxjudge 가 '판정 못 함' 이라고 한다"));
    put(r, "not_verified", n);
    std::string err;
    if (!files.writeText(outJ, dump(r), err) || !files.commit(outJ, err)) console->warning(std::string("[") + kOp + "] 보고를 쓰지 못했다: " + err);
}

void Job::go() {
    put(rep, "model", fileMark(model));
    read();
    pickGap();
    readTies();
    grow();
    for (const auto& a : ring) for (const auto& b : ring) if (a.first < b.first) near(a.first, b.first);
    sortContacts();

    // 접촉 수의 표 — 원래 · 두 쪽이 다 안쪽 · 묶음에 넣은 것
    std::map<std::string, std::array<long long, 3>> table;
    size_t inner = 0;
    Json cs = jArray();
    for (const auto& k : cons) {
        auto& t = table[k.e->def.type];
        ++t[0];
        if (k.action != "dropped") { ++t[1]; ++t[2]; ++inner; }
    }
    hold();
    floating();

    keep.assign(L().size(), 0);
    takeBlocks();
    takeTies();
    std::vector<char> mark(L().size(), 0);
    takeInitial(L(), fw, mark, "model");
    for (size_t i = 0; i < mark.size(); ++i) if (mark[i]) keep[i] = 1;
    Lines extra;
    Json initial = jObject(), fromFiles = jArray();
    for (const auto& f : initialFiles) {
        const Lines X = readLines(f);
        const bool own = std::any_of(X.begin(), X.end(), [](const std::string& l) { return deckscan::isKeywordLine(l) && deckscan::kwBare(deckscan::keywordToken(l)) == "*KEYWORD"; });
        const int w = own ? deckFieldWidth(X) : fw;
        const size_t was = stressCards + refRows;
        std::vector<char> mk(X.size(), 0);
        takeInitial(X, w, mk, Platform::getFilename(f));
        if (stressCards + refRows == was) throw Stop(kMissing, "initial 에 묶음의 요소 · 절점에 걸린 초기응력이나 기준 형상이 없다: " + f);
        const char sign = (w >= 20) == (fw >= 20) ? 0 : w >= 20 ? '+' : '-';
        extra.push_back("$ relaxbundle: from " + Platform::getFilename(f));
        for (size_t i = 0; i < X.size(); ++i) if (mk[i]) extra.push_back(deckscan::isKeywordLine(X[i]) ? include_closure::signedKeyword(X[i], sign) : X[i]);
        fromFiles.arr.push_back(fileMark(f));
    }
    if (stressCards + refRows == 0) warn("묶음의 부품에 초기응력도 기준 형상도 없다 — 풀 것이 없는 덱이다. 누른 응력 파일을 덱이 끌어오는지 보거나 initial 에 적는다");

    // 접촉 — 힘을 재기만 하는 것 · 다른 접촉을 고치는 카드는 세지 않는다
    {
        std::set<int> known;
        for (const auto& k : cons) known.insert(k.e->def.startLine);
        for (const auto& d : ct_parseContacts(L(), fw)) if (!known.count(d.startLine)) drop("*CONTACT_" + cards::upper(d.type), 1, "두 면을 막지도 묶지도 않는 카드다");
    }
    for (auto& k : cons) {
        const ContactDef& d = k.e->def;
        const auto a = static_cast<size_t>(d.startLine), b = static_cast<size_t>(d.endLine);
        if (k.action != "dropped") {
            const int types[2] = {d.sstyp, d.mstyp}, ids[2] = {d.ssid, d.msid};
            for (int s = 0; s < 2; ++s) {
                const SetKind kind = types[s] == 0 ? SetKind::Segment : types[s] == 1 ? SetKind::Shell : types[s] == 4 ? SetKind::Node : SetKind::Part;
                if (types[s] == 3 || types[s] == 5 || ids[s] == 0) continue;
                if (types[s] < 0 || types[s] > 6) throw Stop(kRefused, d.fullKeyword + " 의 면 종류 " + std::to_string(types[s]) + " 은 묶음에 옮기는 법을 정하지 않았다");
                want.emplace(std::make_pair(static_cast<int>(kind), ids[s]), false);
            }
            if (k.action == "slid") slide(k);
            else {
                for (size_t i = a; i < b; ++i) keep[i] = 1;
                if (!d.idCid) {                                // 번호가 없는 접촉 — 판정이 rcforc 와 짝짓게 번호를 단다
                    if (d.hasMpp || d.hasId || d.hasTitle) assume("contacts[" + std::to_string(d.index) + "].interface", "없음", "번호가 없는 접촉이고 카드 꼴 때문에 번호를 달지 못했다", "rcforc 의 어느 줄인지 몰라 판정이 그 부품의 압력을 견주지 못한다");
                    else {
                        const char sign = d.cw >= 20 && fw < 20 ? '+' : d.cw < 20 && fw >= 20 ? '-' : 0;
                        std::string cid = std::to_string(k.interface);
                        cid.insert(0, static_cast<size_t>(d.cw) - cid.size(), ' ');
                        instead[a] = {include_closure::signedKeyword("*CONTACT_" + cards::upper(d.type) + "_ID", sign), cid + "relaxbundle numbered"};
                        keep[a] = 0;
                    }
                }
                if (d.hasCardC && d.ignore_ >= 1) warn("접촉 [" + std::to_string(d.index) + "] 의 IGNORE 가 " + std::to_string(d.ignore_) + " 이다 — 처음의 겹침을 없는 것으로 보아 누른 힘이 그만큼 사라진다");
            }
        }
        Json o = jObject();
        put(o, "index", jInt(d.index));
        put(o, "cid", d.idCid ? jInt(d.idCid) : jNull());
        put(o, "name", jText(d.idTitle));
        put(o, "action", jText(k.action));
        put(o, "type", jText(d.type));
        if (k.action != "dropped") {
            put(o, "interface", jInt(!d.idCid && k.action == "kept" && (d.hasMpp || d.hasId || d.hasTitle) ? 0 : k.interface));
            put(o, "type_in_bundle", jText(k.type));
            put(o, "a_pids", jList(std::vector<int>(k.in[0].begin(), k.in[0].end())));
            put(o, "b_pids", jList(std::vector<int>(k.in[1].begin(), k.in[1].end())));
        } else put(o, "why", jText(k.why));
        cs.arr.push_back(o);
    }
    rigidFix();

    // 고정
    std::string add;
    if (!held.empty()) {
        const int sid = above(nextSet, "세트 번호");
        add += "$ relaxbundle: cut boundary\n*SET_NODE_LIST\n" + i10(sid) + "\n";
        size_t i = 0;
        for (int n : held) { add += i10(n) + (i % 8 == 7 || i + 1 == held.size() ? "\n" : ""); ++i; }
        add += "*BOUNDARY_SPC_SET\n$     NSID       CID      DOFX      DOFY      DOFZ     DOFRX     DOFRY     DOFRZ\n" + i10(sid) + i10(0);
        for (int k = 0; k < 6; ++k) add += i10(1);
        add += "\n";
    }
    Json solve = jObject();
    const std::string cards_ = solveCards(solve);
    const auto push = [&](Lines& out, const std::string& text) { const Lines l = ownCards(text); out.insert(out.end(), l.begin(), l.end()); };

    // 절점 — 요소가 쓰는 것과 남긴 카드(좌표계 · 구속)가 가리키는 것
    std::unordered_set<int> nodes = used;
    for (const auto& r : noderefs::find(L(), fw, [&](int n) { return !used.count(n) && m.node(n) != nullptr; }).refs) if (keep[r.line]) nodes.insert(r.value);
    for (const auto& kv : want) if (kv.second) for (const auto& s : m.sets) if (s.kind == SetKind::Node && s.id == kv.first.second) for (int n : s.ids) if (!at.count(n) && m.node(n)) nodes.insert(n);
    int width = 0;
    size_t head = 0;
    for (size_t i = 0; i < L().size(); ++i) {
        if (deckscan::isKeywordLine(L()[i])) { width = deckscan::kwBare(deckscan::keywordToken(L()[i])) == "*NODE" ? keywordFieldWidth(L()[i], fw) : 0; head = i; continue; }
        if (width && deckscan::isDataLine(L()[i]) && nodes.count(deckscan::nodeLineId(L()[i], width))) { keep[i] = 1; keep[head] = 1; }
    }

    // 덱 — 남긴 줄은 원래 차례 · 글자 그대로다. 남긴 카드가 가리키는 세트가 빠졌으면 넣고 다시 짓는다
    Lines out;
    for (int round = 0;; ++round) {
        std::map<size_t, Lines> put_ = instead;
        std::set<int> empty;
        for (const auto& kv : want) {
            Lines s = setLines(static_cast<SetKind>(kv.first.first), kv.first.second, kv.second);
            if (s.empty()) { empty.insert(kv.first.second); continue; }
            for (const auto& x : m.sets) if (static_cast<int>(x.kind) == kv.first.first && x.id == kv.first.second) { put_[m.deck.blocks[static_cast<size_t>(x.blocks.front())].begin] = std::move(s); break; }
        }
        out.clear();
        std::string first = "*KEYWORD";
        for (const auto& b : m.deck.blocks) if (b.keyword == "*KEYWORD" && b.begin < b.end) { first = L()[b.begin]; break; }
        out.push_back(first);
        push(out, "*TITLE\nrelaxbundle\n$ " + versionText() + " - relax bundle cut from " + Platform::getFilename(model) + "\n" + cards_);
        for (size_t i = 0; i < L().size(); ++i) {
            if (const auto it = put_.find(i); it != put_.end()) out.insert(out.end(), it->second.begin(), it->second.end());
            else if (keep[i]) out.push_back(L()[i]);
        }
        out.insert(out.end(), extra.begin(), extra.end());
        push(out, add);
        out.push_back("*END");
        size_t fresh = 0;
        for (const auto& d : checkSetReferences(out).dangling)
            for (const auto& s : m.sets) if (s.id == d.id && s.resolved) fresh += want.emplace(std::make_pair(static_cast<int>(s.kind), s.id), true).second;
        if (!fresh || round == 4) break;
    }

    // ── 보고 ──
    Json counts = jObject(), types = jArray();
    put(counts, "in_model", jInt(static_cast<long long>(cons.size())));
    put(counts, "both_sides_inside", jInt(static_cast<long long>(inner)));
    put(counts, "in_bundle", jInt(static_cast<long long>(inner)));
    for (const auto& kv : table) {
        Json t = jObject();
        put(t, "type", jText(kv.first));
        put(t, "in_model", jInt(kv.second[0]));
        put(t, "both_sides_inside", jInt(kv.second[1]));
        put(t, "in_bundle", jInt(kv.second[2]));
        types.arr.push_back(t);
    }
    put(counts, "by_type", types);
    put(rep, "solve", solve);
    Json ps = jArray();
    long long elems = 0;
    for (const auto& kv : ring) {
        const Info& p = info.at(kv.first);
        Json o = jObject();
        put(o, "pid", jInt(kv.first));
        put(o, "name", jText(p.name));
        put(o, "ring", jInt(kv.second));
        put(o, "elements", jInt(static_cast<long long>(p.elems.size())));
        put(o, "rigid", jBool(p.rigid));
        put(o, "held", jText(heldRigid.count(kv.first) ? "rigid" : outerHeld.count(kv.first) ? "outer_face" : "none"));
        ps.arr.push_back(o);
        elems += static_cast<long long>(p.elems.size());
    }
    put(rep, "parts", ps);
    put(rep, "contact_counts", counts);
    put(rep, "contacts", cs);
    // 고정한 자리가 눌린 부품에서 얼마나 떨어져 있나 — core 의 상자까지의 거리로 잰다
    Json bd = jObject();
    put(bd, "nodes", jInt(static_cast<long long>(held.size())));
    put(bd, "shared_with_removed_parts", jInt(static_cast<long long>(heldShared.size())));
    put(bd, "cut_constraints", jInt(static_cast<long long>(heldCut.size())));
    put(bd, "outer_faces", jInt(static_cast<long long>(heldOuter.size())));
    put(bd, "rigid_parts", jList(std::vector<int>(heldRigid.begin(), heldRigid.end())));
    put(bd, "spc_kept_from_model", jInt(static_cast<long long>(spcRows)));
    if (!held.empty()) {
        V3 lo{{1e300, 1e300, 1e300}}, hi{{-1e300, -1e300, -1e300}};
        for (int p : core) for (size_t k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], info.at(p).lo[k]); hi[k] = std::max(hi[k], info.at(p).hi[k]); }
        double near_ = 1e300, t = 0;
        for (int n : held) { const V3 x = xyz(n); double d = 0; for (size_t k = 0; k < 3; ++k) { const double q = std::max({lo[k] - x[k], x[k] - hi[k], 0.0}); d += q * q; } near_ = std::min(near_, std::sqrt(d)); }
        for (const auto& kv : ring) if (kv.second == 1) t = std::max(t, info.at(kv.first).thin());
        put(bd, "distance_from_core_mm", jReal(near_));
        put(bd, "neighbor_thickness_mm", jReal(t));
        put(bd, "distance_over_thickness", jReal(t > 0 ? near_ / t : std::nan("")));
        if (t > 0 && near_ < 5 * t) warn("고정한 자리가 눌린 부품에서 이웃 두께의 " + g(near_ / t) + " 배 떨어져 있다 — 5 배보다 가까우면 이웃이 휘어 주지 못해 힘이 커진다. neighbors.rings 를 늘린다");
    }
    put(rep, "boundary", bd);
    put(initial, "stress_elements", jInt(static_cast<long long>(stressCards)));
    put(initial, "reference_nodes", jInt(static_cast<long long>(refRows)));
    put(initial, "files", fromFiles);
    put(rep, "initial", initial);

    // ── 쓰고 되읽는다 ──
    std::error_code ec;
    fs::create_directories(dir, ec);
    if (!fs::is_directory(dir, ec)) throw Stop(kBadInput, "output 폴더를 만들 수 없다: " + dir);
    std::string text, tmp, why;
    for (const auto& l : out) { text += l; text += '\n'; }
    text = deck_newline::apply(text, deck_newline::detect(model));   // 줄 끝은 원래 덱을 따른다
    staged_write::sweepStale(outK);
    if (!files.reserve(outK, ".k", tmp, why)) throw Stop(kBadInput, "output 에 쓸 수 없다: " + why);
    std::FILE* f = std::fopen(tmp.c_str(), "wb");
    const bool wrote = f && std::fwrite(text.data(), 1, text.size(), f) == text.size();
    if (!f || std::fclose(f) != 0 || !wrote) throw Stop(kInternal, "묶음 덱을 쓰지 못했다: " + outK);
    std::vector<std::string> wrong;
    Model back;
    if (!solver_export::buildModel(tmp, back, why, true)) wrong.push_back("낸 덱을 되읽지 못했다 — " + why);
    else {
        long long n = 0;
        std::set<int> got;
        for (const auto& e : back.elems) if (e.pid > 0) { ++n; got.insert(e.pid); }
        std::set<int> expect;
        for (const auto& kv : ring) expect.insert(kv.first);
        if (n != elems || got != expect) wrong.push_back("낸 덱의 요소가 " + std::to_string(n) + " 개다 — 묶음의 부품에는 " + std::to_string(elems) + " 개가 있다");
        const auto now = ct_existingContacts(back.deck.lines, include_closure::Closure{}, {}, {}, KFileReader().readFileWithIncludes(tmp), false);
        std::vector<const Con*> in;
        for (const auto& k : cons) if (k.action != "dropped") in.push_back(&k);
        if (now.contacts.size() != in.size()) wrong.push_back("낸 덱의 접촉이 " + std::to_string(now.contacts.size()) + " 개다 — 안쪽 접촉은 " + std::to_string(in.size()) + " 개다");
        else for (size_t i = 0; i < in.size(); ++i)
            if (now.contacts[i].pids[0] != in[i]->in[0] || now.contacts[i].pids[1] != in[i]->in[1]) { wrong.push_back("접촉 [" + std::to_string(in[i]->e->def.index) + "] 이 낸 덱에서 다른 부품을 가리킨다"); break; }
        std::set<int> sets, eids, lost;
        for (const auto& d : checkSetReferences(back.deck.lines).dangling) sets.insert(d.id);
        for (const auto& d : checkElementReferences(back.deck.lines).dangling) eids.insert(d.id);
        for (const auto& r : noderefs::find(back.deck.lines, back.deck.fieldWidth, [&](int q) { return back.node(q) == nullptr; }).refs) lost.insert(r.value);
        if (!sets.empty()) wrong.push_back("낸 덱에 없는 세트를 가리키는 카드가 있다: 세트 " + some(sets));
        if (!eids.empty()) wrong.push_back("낸 덱에 없는 요소를 가리키는 카드가 있다: 요소 " + some(eids));
        if (!lost.empty()) wrong.push_back("낸 덱에 없는 절점을 가리키는 카드가 있다: 절점 " + some(lost));
    }
    put(rep, "deck", fileMark(tmp));
    for (auto& kv : rep.obj) if (kv.first == "deck") put(kv.second, "name", jText(Platform::getFilename(outK)));
    if (!wrong.empty()) throw Stop(kSelfCheck, wrong);
    if (!files.commit(outK, why)) throw Stop(kInternal, "묶음 덱을 바꿔 넣지 못했다: " + why);

    size_t slid = 0;
    for (const auto& k : cons) slid += k.action == "slid";
    console->println("[relaxbundle] 부품 " + std::to_string(ring.size()) + " (core " + std::to_string(core.size()) + ") · 요소 " + std::to_string(elems) + " · 초기응력 요소 " + std::to_string(stressCards) + " · 기준 형상 절점 " + std::to_string(refRows));
    console->println("[relaxbundle] 접촉 — 원래 " + std::to_string(cons.size()) + " · 두 쪽이 안쪽 " + std::to_string(inner) + " · 묶음 " + std::to_string(inner) + " (그 가운데 일반 접촉으로 푼 것 " + std::to_string(slid) + ")");
    console->println("[relaxbundle] 고정 — 절점 " + std::to_string(held.size()) + " · 강체 " + std::to_string(heldRigid.size()));
    console->println("[relaxbundle] Done     -> " + outK);
}

int body(const std::string& yaml, ConsoleOutput& console) {
    Job j;
    j.console = &console;
    j.config(yaml);
    int code = kOk;
    std::vector<std::string> why;
    try {
        j.go();
    } catch (const Stop& s) {
        code = s.code;
        why = s.why;
    }
    if (code != kOk) j.files.discardAll();
    if (code == kOk || code >= kMissing) {
        std::error_code ec;
        fs::create_directories(j.dir, ec);
        j.writeReport(code, why);
    }
    say(console, j.files.takeNotes(), kOp);
    if (code != kOk) throw Stop(code, why);
    console.println("[relaxbundle] Report   -> " + j.outJ);
    return kOk;
}

}  // namespace

int runRelaxBundle(const std::string& yamlFile, ConsoleOutput& console) { return relaxkit::run(kOp, console, body, yamlFile); }
