// 기준 형상 카드(*INITIAL_FOAM_REFERENCE_GEOMETRY)의 읽기 · 강체 이동 · 새 절점 보간 · 어긋남 셈
#include "parser/FoamReference.h"

#include "parser/CardCut.h"
#include "parser/ElementCardLayout.h"
#include "parser/IncludeClosure.h"
#include "parser/KFileReader.h"
#include "util/YamlComment.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <map>
#include <unordered_set>

namespace KooRemapper {
namespace foamref {

namespace {

const char* const kCard = "*INITIAL_FOAM_REFERENCE_GEOMETRY";

// 파일에 이 카드 · 인클루드가 있나 — 큰 덱을 줄로 나누지 않고 훑는다
void sniff(const std::string& path, bool& card, bool& include) {
    std::ifstream f(path, std::ios::binary);
    const std::string want(kCard);
    const size_t keep = want.size() + 1;
    std::string buf(1 << 20, '\0'), tail = "\n";
    while (f && !(card && include)) {   // 카드가 앞에 있어도 뒤의 인클루드에 줄이 더 있을 수 있다
        f.read(&buf[0], static_cast<std::streamsize>(buf.size()));
        const size_t got = static_cast<size_t>(f.gcount());
        if (!got) break;
        std::string s = tail + buf.substr(0, got);
        for (const char *p = s.data(), *end = p + s.size(); (p = static_cast<const char*>(std::memchr(p, '*', static_cast<size_t>(end - p)))) != nullptr; ++p) {
            const size_t i = static_cast<size_t>(p - s.data());
            if (i == 0 || s[i - 1] != '\n') continue;
            const std::string k = cards::upper(s.substr(i, want.size()));
            card = card || k == want;
            include = include || k.rfind("*INCLUDE", 0) == 0;
        }
        tail = s.substr(s.size() > keep ? s.size() - keep : 0);
    }
}

std::vector<std::string> readLines(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    yamlSkipBOM(f);
    std::vector<std::string> L;
    for (std::string l; std::getline(f, l);) {
        while (!l.empty() && l.back() == '\r') l.pop_back();
        L.push_back(std::move(l));
    }
    return L;
}

// 덱 하나를 읽는다. 카드가 없으면 false — 메시는 카드가 있거나 always 일 때만 읽는다
bool load(const std::string& path, bool always, Mesh& mesh, std::unordered_map<int, Vector3D>& ref) {
    bool card = false, include = false;
    sniff(path, card, include);
    std::vector<std::string> files{path};
    if (include)
        for (const auto& f : include_closure::readPaths(path).files) {
            files.push_back(f.path);
            bool more = false;
            sniff(f.path, card, more);
        }
    if (!card && !always) return false;
    if (card) {
        int fw = 8;
        for (size_t k = 0; k < files.size(); ++k) {
            const auto L = readLines(files[k]);
            if (k == 0) fw = deckFieldWidth(L);
            for (const auto& r : rows(L, fw).rows) ref[r.nid] = r.x;
        }
    }
    mesh = KFileReader().readFileWithIncludes(path);
    return card;
}

// 이 카드를 받는 요소 꼴 — 솔리드 ELFORM 1 · 2 · 10 · 15(Vol_I *INITIAL_FOAM_REFERENCE_GEOMETRY · 셸은 2차원 해석의 13 ~ 15 뿐). 받으면 빈 글
std::string otherForm(const Mesh& mesh, const Element& e) {
    if (mesh.thickShellIds.count(e.id)) return "두께 셸";
    if (e.type == ElementType::QUAD4) return "셸";
    const auto it = mesh.partSolidElform.find(e.partId);
    const int form = it == mesh.partSolidElform.end() ? 1 : it->second;
    return form == 0 || form == 1 || form == 2 || form == 10 || form == 15 ? std::string() : "솔리드 ELFORM " + std::to_string(form);
}

bool allRows(const Mesh& mesh, const Element& e, const std::unordered_map<int, Vector3D>& ref) {
    bool all = true;
    mesh.forEachElementNode(e, [&](int n) { all = all && ref.count(n) > 0; });
    return all;
}

struct Rigid { Vector3D from, to, p[3], q[3]; };   // 점 하나와 앞뒤의 직교 틀

// 앞뒤 자리가 강체 이동 하나로 설명되나
bool rigidOf(const std::vector<Vector3D>& a, const std::vector<Vector3D>& b, Rigid& r) {
    Vector3D lo = a[0], hi = a[0];
    for (const auto& p : a) {
        lo = Vector3D(std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z));
        hi = Vector3D(std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z));
    }
    const double size = (hi - lo).magnitude(), tol = 1e-6 * size + 1e-12;
    r.from = a[0];
    r.to = b[0];
    // 가장 먼 점 둘로 틀을 세운다 — 짧은 변으로 세우면 회전의 오차가 커진다
    size_t i1 = 0, i2 = 0;
    for (size_t i = 0; i < a.size(); ++i) if ((a[i] - a[0]).magnitude() > (a[i1] - a[0]).magnitude()) i1 = i;
    const Vector3D along = a[i1] - a[0];
    double far = 0;
    for (size_t i = 0; i < a.size(); ++i) {
        const double d = along.cross(a[i] - a[0]).magnitude();
        if (d > far) { far = d; i2 = i; }
    }
    auto frame = [&](const std::vector<Vector3D>& v, Vector3D f[3]) {
        const Vector3D u = v[i1] - v[0], n = u.cross(v[i2] - v[0]);
        if (u.magnitude() <= 0 || n.magnitude() <= 0) return false;
        f[0] = u * (1.0 / u.magnitude());
        f[2] = n * (1.0 / n.magnitude());
        f[1] = f[2].cross(f[0]);
        return true;
    };
    if (far <= 1e-9 * size * size || !frame(a, r.p) || !frame(b, r.q)) {   // 한 점 · 한 줄 — 평행이동만 본다
        for (int k = 0; k < 3; ++k) r.p[k] = r.q[k] = Vector3D(k == 0, k == 1, k == 2);
    }
    for (size_t i = 0; i < a.size(); ++i) {
        const Vector3D d = a[i] - r.from;
        const Vector3D at = r.to + r.q[0] * r.p[0].dot(d) + r.q[1] * r.p[1].dot(d) + r.q[2] * r.p[2].dot(d);
        if (!((at - b[i]).magnitude() <= tol)) return false;
    }
    return true;
}

}  // namespace

bool isCard(const std::string& kw) { return kw == kCard || kw == std::string(kCard) + "_RAMP"; }

Rows rows(const std::vector<std::string>& L, int deckFw) {
    Rows out;
    for (size_t i = 0; i < L.size(); ++i) {
        if (!cardcut::isKeywordLine(L[i])) continue;
        const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
        if (kw == "*END") break;
        if (!isCard(kw)) continue;
        const int w = keywordFieldWidth(L[i], deckFw);
        bool ramp = kw != kCard;
        for (size_t j = i + 1; j < L.size() && !cardcut::isKeywordLine(L[j]); ++j) {
            if (cardcut::isCommentLine(L[j])) continue;
            if (ramp) { ramp = false; continue; }   // NDTRRG 줄은 비어도 카드다(0 — Vol_I)
            if (cardcut::isBlank(L[j])) continue;
            Row r;
            double x[3];
            if (!deckscan::readNodeLine(L[j], w, r.nid, x)) continue;   // *NODE 와 칸이 같다(NID · X · Y · Z)
            r.line = j;
            r.width = w;
            r.x = Vector3D(x[0], x[1], x[2]);
            out.rows.push_back(r);
            out.last = j;
        }
    }
    return out;
}

std::string rowLine(int nid, const Vector3D& x, int width) {
    const std::string n = std::to_string(nid);
    std::string s = std::string(static_cast<size_t>(width) - std::min(n.size(), static_cast<size_t>(width)), ' ') + n;
    for (double v : {x.x, x.y, x.z}) s += newnoderefs::realField(v, realFieldWidth(width));
    return s;
}

size_t moveWithMesh(std::vector<std::string>& L, int deckFw, const Mesh& mesh, const At& before, const At& after) {
    const Rows have = rows(L, deckFw);
    std::unordered_map<int, int> up;   // 이어진 덩어리
    std::function<int(int)> root = [&](int n) {
        while (up[n] != n) n = up[n] = up[up[n]];
        return n;
    };
    bool moved = false;
    for (const auto& r : have.rows) {
        Vector3D a, b;
        up.emplace(r.nid, r.nid);
        moved = moved || (before(r.nid, a) && after(r.nid, b) && (b - a).magnitude() > 0);
    }
    if (!moved) return 0;
    // 절점이 모두 줄을 가진 요소끼리 잇는다 — 줄 없는 이웃(절점을 나눠 쓰는 옆 부품)이 늘어나도 이 부품은 강체로 움직인 것이다
    const std::unordered_map<int, int> own = up;
    std::unordered_set<int> inFull;
    auto join = [&](const Element& e, bool loose) {
        int first = 0;
        mesh.forEachElementNode(e, [&](int n) {
            if (loose && inFull.count(n)) return;
            if (!first) first = n;
            up.emplace(n, n);
            up[root(n)] = root(first);
        });
    };
    for (const auto& [eid, e] : mesh.elements) {
        (void)eid;
        bool full = true;
        mesh.forEachElementNode(e, [&](int n) { full = full && own.count(n) > 0; });
        if (!full) continue;
        join(e, false);
        mesh.forEachElementNode(e, [&](int n) { inFull.insert(n); });
    }
    // 그런 요소가 하나도 없는 줄(일부 절점만 적은 카드 · 방금 쪼갠 파트)은 줄이나 새 절점이 하나라도 든 요소로 잇는다. 새 절점은 앞 자리가 없어
    // 견주는 데서만 빠진다 — 잇는 데서도 빼면 덩어리가 절점 하나로 갈라져 돌린 것을 평행이동으로 읽는다
    if (std::any_of(have.rows.begin(), have.rows.end(), [&](const Row& r) { return !inFull.count(r.nid); }))
        for (const auto& [eid, e] : mesh.elements) {
            (void)eid;
            bool some = false;
            mesh.forEachElementNode(e, [&](int n) { Vector3D p; some = some || (own.count(n) && !inFull.count(n)) || !before(n, p); });
            if (some) join(e, true);
        }
    std::unordered_map<int, std::pair<std::vector<Vector3D>, std::vector<Vector3D>>> groups;
    std::unordered_set<int> broken;   // 자리를 모르는 절점이 든 덩어리
    std::vector<int> nodes;
    for (const auto& [n, p] : up) { (void)p; nodes.push_back(n); }
    std::sort(nodes.begin(), nodes.end());
    for (int n : nodes) {
        Vector3D a, b;
        if (!before(n, a)) { if (own.count(n)) broken.insert(root(n)); continue; }   // 줄 없는 새 절점은 견줄 앞 자리가 없을 뿐이다
        if (!after(n, b)) { broken.insert(root(n)); continue; }
        auto& g = groups[root(n)];
        g.first.push_back(a);
        g.second.push_back(b);
    }
    std::unordered_map<int, Rigid> how;
    for (const auto& [g, ab] : groups) {
        bool still = true;
        for (size_t i = 0; i < ab.first.size() && still; ++i) still = (ab.second[i] - ab.first[i]).magnitude() == 0;
        Rigid r;
        if (!still && !broken.count(g) && rigidOf(ab.first, ab.second, r)) how.emplace(g, r);
    }
    size_t n = 0;
    for (const auto& r : have.rows) {
        const auto it = how.find(root(r.nid));
        if (it == how.end()) continue;
        const Rigid& t = it->second;
        const Vector3D d = r.x - t.from;
        L[r.line] = rowLine(r.nid, t.to + t.q[0] * t.p[0].dot(d) + t.q[1] * t.p[1].dot(d) + t.q[2] * t.p[2].dot(d), r.width);
        ++n;
    }
    return n;
}

size_t addForBorn(std::vector<std::string>& L, int deckFw, const std::vector<newnoderefs::Born>& born, const std::function<bool(int)>& alive) {
    if (born.empty()) return 0;
    const Rows have = rows(L, deckFw);
    if (have.rows.empty()) return 0;
    std::unordered_map<int, Vector3D> ref;
    for (const auto& r : have.rows) ref[r.nid] = r.x;
    std::vector<std::string> add;
    for (const auto& b : born) {
        if (b.parents.empty() || ref.count(b.id) || !alive(b.id)) continue;
        Vector3D x(0, 0, 0);
        double sum = 0;
        bool all = true;
        for (size_t k = 0; k < b.parents.size() && all; ++k) {
            const auto it = ref.find(b.parents[k]);
            all = it != ref.end();
            if (!all) break;
            const double w = b.weights.size() == b.parents.size() ? b.weights[k] : 1.0;
            x = x + it->second * w;
            sum += w;
        }
        if (!all || sum == 0) continue;
        x = x * (1.0 / sum);
        ref[b.id] = x;   // 뒤에 난 절점의 부모가 될 수 있다
        add.push_back(rowLine(b.id, x, have.rows.back().width));
    }
    L.insert(L.begin() + static_cast<std::ptrdiff_t>(have.last + 1), add.begin(), add.end());
    return add.size();
}

Snapshot read(const std::string& path) {
    Snapshot s;
    Mesh mesh;
    if (path.empty() || !load(path, false, mesh, s.ref)) return s;
    for (const auto& [nid, n] : mesh.nodes) s.pos[nid] = n.position;
    for (const auto& [eid, e] : mesh.elements) {
        const bool full = s.elems[eid] = allRows(mesh, e, s.ref);
        if (full) { s.parts.insert(e.partId); s.forms.insert(otherForm(mesh, e)); }
    }
    for (const auto& [eid, e] : mesh.elements) { (void)eid; if (!s.parts.count(e.partId)) s.plain.insert(e.partId); }
    return s;
}

std::string changes(const std::string& op, const Snapshot& before, const std::string& outPath) {
    if (before.empty()) return std::string();
    Mesh mesh;
    std::unordered_map<int, Vector3D> ref;
    load(outPath, true, mesh, ref);
    size_t lost = 0, moved = 0, bare = 0;
    int firstLost = 0, firstMoved = 0, firstBare = 0;
    auto count = [](size_t& n, int& first, int nid) { if (!n++ || nid < first) first = nid; };
    double size = 0;
    for (const auto& [nid, n] : mesh.nodes) { (void)nid; size = std::max({size, std::fabs(n.position.x), std::fabs(n.position.y), std::fabs(n.position.z)}); }
    const double tol = 1e-6 * size;
    for (const auto& [nid, x] : ref) {
        const Node* now = mesh.getNode(nid);
        const auto was = before.pos.find(nid);
        if (!now) { if (was != before.pos.end()) count(lost, firstLost, nid); continue; }
        const auto r0 = before.ref.find(nid);
        if (was == before.pos.end() || r0 == before.ref.end()) continue;
        if ((now->position - was->second).magnitude() <= tol) continue;
        // 강체로 함께 옮긴 줄은 절점까지의 거리가 그대로다
        if (std::fabs((x - now->position).magnitude() - (r0->second - was->second).magnitude()) > tol) count(moved, firstMoved, nid);
    }
    std::unordered_set<int> seen;
    std::map<std::string, std::set<int>> forms;   // 이 명령이 새로 만든 꼴 → 파트
    for (const auto& [eid, e] : mesh.elements) {
        if (allRows(mesh, e, ref)) {
            const std::string f = otherForm(mesh, e);
            if (!f.empty() && !before.forms.count(f)) forms[f].insert(e.partId);
            continue;
        }
        // 줄이 있던 요소만 센다 — 번호가 그대로면 그 요소의 앞 상태로, 새 요소면 줄이 하나라도 남았나로 본다(줄이 없던 파트의 새 요소는 뺀다)
        const auto was = before.elems.find(eid);
        bool some = was != before.elems.end() && was->second;
        if (was == before.elems.end() && !before.plain.count(e.partId)) mesh.forEachElementNode(e, [&](int n) { some = some || ref.count(n) > 0; });
        if (!some) continue;
        mesh.forEachElementNode(e, [&](int n) {
            if (!ref.count(n) && !before.pos.count(n) && seen.insert(n).second) count(bare, firstBare, n);
        });
    }
    const std::string head = op + ": " + kCard + "(응력이 없을 때의 모양)";
    if (ref.empty())
        return head + " 이 산출에 없다(입력에는 " + std::to_string(before.ref.size()) + " 줄) — 그 부품이 응력 없이 시작한다. 필요하면 산출의 메시에 맞춰 카드를 다시 지어 붙인다";
    std::string what;
    auto say = [&](const std::string& s) { what += (what.empty() ? "" : " · ") + s; };
    if (moved) say("절점 " + std::to_string(moved) + " 개(첫 번호 " + std::to_string(firstMoved) + ")가 변형되며 옮겨졌는데 줄은 앞 메시의 것 그대로다");
    if (bare) say("줄이 있는 요소에 줄이 없는 새 절점이 " + std::to_string(bare) + " 개(첫 번호 " + std::to_string(firstBare) + ") 생겼다");
    if (lost) say("없어진 절점을 가리키는 줄이 " + std::to_string(lost) + " 개(첫 번호 " + std::to_string(firstLost) + ") 남았다");
    std::string kinds;
    for (const auto& [f, pids] : forms) kinds += (kinds.empty() ? "" : " · ") + f + "(PID " + std::to_string(*pids.begin()) + (pids.size() > 1 ? " 외 " + std::to_string(pids.size() - 1) + " 개" : "") + ")";
    if (!kinds.empty())
        kinds = " 줄이 있는 요소가 " + kinds + " 이 됐다 — 매뉴얼(Vol_I)이 이 카드를 받는다고 적은 것은 솔리드 ELFORM 1 · 2 · 10 · 15 뿐이라 LS-DYNA 가 줄을 쓰지 않을 수 있다";
    if (what.empty()) return kinds.empty() ? what : head + " —" + kinds;
    return head + " 이 산출의 메시와 맞지 않는다 — " + what +
           ". LS-DYNA 는 이 카드와 메시의 차이를 처음 변형으로 본다 — 고친 메시에 맞춰 카드를 다시 짓거나, 필요 없으면 strip(keywords: [\"" + kCard + "\"])으로 뺀다" + (kinds.empty() ? "" : "." + kinds);
}

}  // namespace foamref
}  // namespace KooRemapper
