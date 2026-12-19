// deck_variants 의 덱 쪽 — 정의를 덱과 대조하고(사전 검사) 후보 하나의 고침(모프 기저 · 옮김 · 간격 · 셸 두께 · 접촉 FS · 질량)을 걸고 쓴 덱을 되읽어 대조한다
#include "assembly/ModelAssembler.h"

#include "assembly/AssemblyConfigReader.h"   // op 칸 — assemble 처리 하나를 같은 리더로

#include "commands/contact_helpers.h"
#include "commands/kw_util.h"     // kw_real — 값을 지키는 가장 짧은 칸 글(contact modify 와 같은 꼴)
#include "core/Mesh.h"
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"
#include "parser/GridCardWalk.h"
#include "parser/KFileReader.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <limits>
#include <map>
#include <set>
#include <unordered_map>
#include <unordered_set>

// 왜 이 파일이 있나 (2026-12-19 · DF-RL4 + DF-RL5 · 사용자 결정 12-12 「묻는 것 여덟」 4 · 12-15 간격 변수).
//
//   후보마다 덱 하나 — 번호(절점 · 요소)는 기준과 같아야 반복(결과 비교 · 최적화)에 쓴다. 그래서 고치는 것은 넷뿐이다 — 절점 자리(모프 기저의 선형 합 ·
//   강체 옮김 · 회전 · 간격 목표), 셸 섹션 두께(나눠 쓰는 섹션은 대상만 사본으로 — G2), 접촉 Card 2 FS, `*ELEMENT_MASS_PART` 한 장.
//
// 지키는 것.
//   · 사전 검사는 후보와 무관한 것을 **전부** 모아 한 번에 거절한다(대상이 덱에 있나 · 기저가 이 덱의 것인가 · 기저가 pids 밖 절점을 옮기나 ·
//     꼴마다 고칠 수 있나 — 요소 두께 카드 · 고르지 않은 두께 · 특수 FS · 같은 PID 의 질량 카드)
//   · 옮김은 follow 로 돈다(결정 7 — 「모프 기저 · 덱 변수의 옮김은 follow 로 돌고 기저가 pids 밖 절점을 옮기면 거절한다」) — 대상 파트와 절점을
//     나눠 쓰는 이웃은 함께 늘어나고 그 이웃 요소에도 품질 관문을 건다
//   · 쓴 덱을 되읽어 번호 집합 · 연결 · 자리 · 카드 값을 대조하고, 옮긴 절점에 닿는 요소에 품질 관문(새로 뒤집힌 솔리드 · 법선이 뒤집힌 셸)을 건다.
//     최소 야코비안 비는 재어 보고만 한다(문턱은 정하지 않았다 — forks)

namespace KooRemapper {
namespace {

using variants::Problem;

std::string num(double v) {
    char b[48];
    std::snprintf(b, sizeof b, "%.6g", v);
    return b;
}

template <class C>
std::string idList(const C& c, size_t cap = 8) {
    std::string s;
    size_t k = 0;
    for (const auto& v : c) {
        if (k == cap) { s += " …"; break; }
        s += (k++ ? ", " : "") + std::to_string(v);
    }
    if (c.size() > cap) s += "(총 " + std::to_string(c.size()) + " 개)";
    return s;
}

Vector3D posOf(const Mesh& m, const std::map<int, Vector3D>& mod, int nid) {
    auto it = mod.find(nid);
    if (it != mod.end()) return it->second;
    const Node* n = m.getNode(nid);
    return n ? n->position : Vector3D(0, 0, 0);
}

bool isSolid(ElementType t) {
    return t == ElementType::HEX8 || t == ElementType::HEX20 || t == ElementType::PENTA6 || t == ElementType::TET4 || t == ElementType::TET10;
}

// 솔리드의 야코비안 — 사면체는 6V(코너 넷 · 상수), 육면체 · 쐐기(축퇴 육면체)는 2×2×2 가우스점의 행렬식(코너 여덟). ratio 는 육면체만(쐐기 ·
// 사면체는 비가 꼴을 말하지 않는다 — 축퇴 사상의 비는 바른 쐐기도 1 이 아니다)
struct Jac { bool ok = false; double mn = 0, mx = 0; bool hasRatio = false; };
Jac solidJac(const Element& e, const std::array<Vector3D, 8>& c) {
    Jac j;
    j.ok = true;
    if (e.type == ElementType::TET4 || e.type == ElementType::TET10) {
        const double v = (c[1] - c[0]).dot((c[2] - c[0]).cross(c[3] - c[0]));
        j.mn = j.mx = v;
        return j;
    }
    static const double xi[8][3] = {{-1, -1, -1}, {1, -1, -1}, {1, 1, -1}, {-1, 1, -1}, {-1, -1, 1}, {1, -1, 1}, {1, 1, 1}, {-1, 1, 1}};
    const double g = 1.0 / std::sqrt(3.0);
    j.mn = std::numeric_limits<double>::max();
    j.mx = -std::numeric_limits<double>::max();
    for (int a = 0; a < 8; ++a) {
        const double r = xi[a][0] * g, s = xi[a][1] * g, t = xi[a][2] * g;
        Vector3D dr(0, 0, 0), ds(0, 0, 0), dt(0, 0, 0);
        for (int k = 0; k < 8; ++k) {
            const double kr = xi[k][0], ks = xi[k][1], kt = xi[k][2];
            dr = dr + c[k] * (0.125 * kr * (1 + ks * s) * (1 + kt * t));
            ds = ds + c[k] * (0.125 * ks * (1 + kr * r) * (1 + kt * t));
            dt = dt + c[k] * (0.125 * kt * (1 + kr * r) * (1 + ks * s));
        }
        const double d = dr.dot(ds.cross(dt));
        j.mn = std::min(j.mn, d);
        j.mx = std::max(j.mx, d);
    }
    j.hasRatio = e.type == ElementType::HEX8 || e.type == ElementType::HEX20;
    return j;
}

bool cornersOf(const Mesh& m, const Element& e, const std::map<int, Vector3D>* mod, std::array<Vector3D, 8>& c) {
    for (int i = 0; i < 8; ++i) {
        const int nid = e.nodeIds[static_cast<size_t>(i)];
        if (mod) {
            auto it = mod->find(nid);
            if (it != mod->end()) { c[static_cast<size_t>(i)] = it->second; continue; }
        }
        const Node* n = m.getNode(nid);
        if (!n) return false;
        c[static_cast<size_t>(i)] = n->position;
    }
    return true;
}

// 셸 법선 — 두 대각선의 외적(이월 적용의 품질 관문과 같은 셈 · 삼각형 n4 = n3 도 같은 쪽)
bool shellNormal(const std::array<Vector3D, 8>& c, Vector3D& n) {
    n = (c[2] - c[0]).cross(c[3] - c[1]);
    return n.magnitude() > 0;
}

// ── 간격 재기 — 옮길 쪽(A)을 방향 d 로 옮길 때 상대(B)와 처음 닿는 거리 ────────────────────────────────
// 두 겉면(솔리드는 경계 면 · 셸은 요소 면 — 코너만)을 d 에 수직인 평면으로 투영해 겹치는 자리마다 깊이 차(B 깊이 − A 깊이)를 잰다 — A 꼭짓점이 든 B 삼각형 ·
// B 꼭짓점이 든 A 삼각형 · 투영에서 엇갈린 A 모서리와 B 모서리(첫 닿음은 이 셋 가운데 하나다). 차가 0 이상인 것이 「앞에 있는 B」 이고 그 최소가 간격이다.
// 음수(뒤에 있는 B — 감싼 상대의 먼 벽)는 옮겨 가며 닿지 않으니 뺀다. 이미 서로 파고든 자리(한쪽 모서리가 다른 쪽 면을 꿰뚫는다)는 따로 본다
struct Tri { std::array<int, 3> n; };
std::vector<Tri> boundaryTris(const Mesh& m, const std::set<int>& pids) {
    std::vector<Tri> out;
    std::map<std::vector<int>, std::pair<int, std::vector<int>>> faces;   // 정렬한 코너 → (수, 감긴 차례)
    auto addPoly = [&](const std::vector<int>& p) {
        std::vector<int> u;
        for (int x : p)
            if (std::find(u.begin(), u.end(), x) == u.end()) u.push_back(x);
        if (u.size() < 3) return;
        for (size_t k = 1; k + 1 < u.size(); ++k) out.push_back({{u[0], u[k], u[k + 1]}});
    };
    for (const auto& [eid, e] : m.elements) {
        (void)eid;
        if (!pids.count(e.partId)) continue;
        if (e.type == ElementType::QUAD4) {
            addPoly({e.nodeIds[0], e.nodeIds[1], e.nodeIds[2], e.nodeIds[3]});
            continue;
        }
        for (const auto& f : topo::facesOf(e.type)) {
            std::vector<int> p;
            for (int i = 0; i < f.n; ++i) p.push_back(e.nodeIds[static_cast<size_t>(f.v[i])]);
            std::vector<int> key = p;
            std::sort(key.begin(), key.end());
            key.erase(std::unique(key.begin(), key.end()), key.end());
            if (key.size() < 3) continue;
            auto& slot = faces[key];
            ++slot.first;
            slot.second = p;
        }
    }
    for (const auto& [k, v] : faces) {
        (void)k;
        if (v.first == 1) addPoly(v.second);
    }
    return out;
}

struct Grid2 {
    double ox = 0, oy = 0, cs = 1;
    std::unordered_map<long long, std::vector<int>> cells;
    static long long key(long long i, long long j) { return (i << 32) ^ (j & 0xffffffffLL); }
    long long ci(double x) const { return static_cast<long long>(std::floor((x - ox) / cs)); }
    long long cj(double y) const { return static_cast<long long>(std::floor((y - oy) / cs)); }
    void add(int id, double x0, double y0, double x1, double y1) {
        for (long long i = ci(x0); i <= ci(x1); ++i)
            for (long long j = cj(y0); j <= cj(y1); ++j) cells[key(i, j)].push_back(id);
    }
    template <class F>
    void visit(double x0, double y0, double x1, double y1, std::vector<int>& stamp, int& tick, F f) const {
        ++tick;
        for (long long i = ci(x0); i <= ci(x1); ++i)
            for (long long j = cj(y0); j <= cj(y1); ++j) {
                auto it = cells.find(key(i, j));
                if (it == cells.end()) continue;
                for (int id : it->second) {
                    if (stamp[static_cast<size_t>(id)] == tick) continue;
                    stamp[static_cast<size_t>(id)] = tick;
                    f(id);
                }
            }
    }
};

struct GapMeasure {
    bool faced = false;      // 앞에 있는 B 가 하나라도 있다
    bool pierced = false;    // 한쪽 모서리가 다른 쪽 면을 꿰뚫는다(이미 파고들었다)
    double gap = 0;
};

GapMeasure measureGap(const Mesh& m, const std::map<int, Vector3D>& mod, const std::vector<Tri>& TA, const std::vector<Tri>& TB,
                      const Vector3D& d, double tol) {
    GapMeasure out;
    // 평면 틀 — d 에 수직인 u · v
    Vector3D a = std::fabs(d.x) < 0.9 ? Vector3D(1, 0, 0) : Vector3D(0, 1, 0);
    Vector3D u = a - d * a.dot(d);
    u = u * (1.0 / u.magnitude());
    const Vector3D v = d.cross(u);
    struct P { double x, y, z; Vector3D p; };
    std::unordered_map<int, P> pa, pb;
    auto proj = [&](std::unordered_map<int, P>& M, const std::vector<Tri>& T) {
        for (const auto& t : T)
            for (int n : t.n)
                if (!M.count(n)) {
                    const Vector3D x = posOf(m, mod, n);
                    M[n] = {x.dot(u), x.dot(v), x.dot(d), x};
                }
    };
    proj(pa, TA);
    proj(pb, TB);
    auto bbox = [](const P& p, const P& q, const P& r) {
        return std::array<double, 4>{std::min({p.x, q.x, r.x}), std::min({p.y, q.y, r.y}), std::max({p.x, q.x, r.x}), std::max({p.y, q.y, r.y})};
    };
    // 칸 크기 — 삼각형 투영 크기의 평균(둘 다)
    double ext = 0;
    size_t cnt = 0;
    for (const auto* T : {&TA, &TB})
        for (const auto& t : *T) {
            const auto& M = T == &TA ? pa : pb;
            const auto b = bbox(M.at(t.n[0]), M.at(t.n[1]), M.at(t.n[2]));
            ext += std::max(b[2] - b[0], b[3] - b[1]);
            ++cnt;
        }
    const double cs = cnt ? std::max(ext / static_cast<double>(cnt), 1e-9) : 1.0;
    auto buildTris = [&](const std::vector<Tri>& T, const std::unordered_map<int, P>& M, Grid2& g) {
        g.cs = cs;
        for (size_t k = 0; k < T.size(); ++k) {
            const auto b = bbox(M.at(T[k].n[0]), M.at(T[k].n[1]), M.at(T[k].n[2]));
            g.add(static_cast<int>(k), b[0], b[1], b[2], b[3]);
        }
    };
    Grid2 gA, gB;
    buildTris(TA, pa, gA);
    buildTris(TB, pb, gB);
    // 모서리(겹친 것 하나씩)
    auto edgesOf = [](const std::vector<Tri>& T) {
        std::set<std::pair<int, int>> s;
        for (const auto& t : T)
            for (int k = 0; k < 3; ++k) {
                int x = t.n[static_cast<size_t>(k)], y = t.n[static_cast<size_t>((k + 1) % 3)];
                if (x > y) std::swap(x, y);
                s.insert({x, y});
            }
        return std::vector<std::pair<int, int>>(s.begin(), s.end());
    };
    const auto EA = edgesOf(TA), EB = edgesOf(TB);
    Grid2 gEB;
    gEB.cs = cs;
    for (size_t k = 0; k < EB.size(); ++k) {
        const P& p = pb.at(EB[k].first);
        const P& q = pb.at(EB[k].second);
        gEB.add(static_cast<int>(k), std::min(p.x, q.x), std::min(p.y, q.y), std::max(p.x, q.x), std::max(p.y, q.y));
    }
    double best = std::numeric_limits<double>::max();
    auto take = [&](double diff) {
        if (diff >= -tol) { out.faced = true; best = std::min(best, diff); }
    };
    // 점이 삼각형(투영) 안이면 그 자리의 깊이
    auto inTri = [](const P& p, const P& q, const P& r, double x, double y, double& depth) {
        const double det = (q.x - p.x) * (r.y - p.y) - (r.x - p.x) * (q.y - p.y);
        if (std::fabs(det) < 1e-300) return false;
        const double l1 = ((q.x - x) * (r.y - y) - (r.x - x) * (q.y - y)) / det;
        const double l2 = ((r.x - x) * (p.y - y) - (p.x - x) * (r.y - y)) / det;
        const double l3 = 1.0 - l1 - l2;
        const double e = -1e-12;
        if (l1 < e || l2 < e || l3 < e) return false;
        depth = l1 * p.z + l2 * q.z + l3 * r.z;
        return true;
    };
    std::vector<int> stampA(TA.size() + 1), stampB(std::max(TB.size(), EB.size()) + 1);
    int tickA = 0, tickB = 0;
    for (const auto& [nid, p] : pa) {
        (void)nid;
        gB.visit(p.x, p.y, p.x, p.y, stampB, tickB, [&](int k) {
            double z = 0;
            if (inTri(pb.at(TB[static_cast<size_t>(k)].n[0]), pb.at(TB[static_cast<size_t>(k)].n[1]), pb.at(TB[static_cast<size_t>(k)].n[2]), p.x, p.y, z))
                take(z - p.z);
        });
    }
    for (const auto& [nid, p] : pb) {
        (void)nid;
        gA.visit(p.x, p.y, p.x, p.y, stampA, tickA, [&](int k) {
            double z = 0;
            if (inTri(pa.at(TA[static_cast<size_t>(k)].n[0]), pa.at(TA[static_cast<size_t>(k)].n[1]), pa.at(TA[static_cast<size_t>(k)].n[2]), p.x, p.y, z))
                take(p.z - z);
        });
    }
    for (const auto& ea : EA) {
        const P& p = pa.at(ea.first);
        const P& p2 = pa.at(ea.second);
        gEB.visit(std::min(p.x, p2.x), std::min(p.y, p2.y), std::max(p.x, p2.x), std::max(p.y, p2.y), stampB, tickB, [&](int k) {
            const P& q = pb.at(EB[static_cast<size_t>(k)].first);
            const P& q2 = pb.at(EB[static_cast<size_t>(k)].second);
            const double rx = p2.x - p.x, ry = p2.y - p.y, sx = q2.x - q.x, sy = q2.y - q.y;
            const double den = rx * sy - ry * sx;
            if (std::fabs(den) <= 1e-12 * (std::fabs(rx * sy) + std::fabs(ry * sx)) || den == 0) return;   // 나란하다 — 꼭짓점 셈이 본다
            const double t = ((q.x - p.x) * sy - (q.y - p.y) * sx) / den;
            const double w = ((q.x - p.x) * ry - (q.y - p.y) * rx) / den;
            if (t < 0 || t > 1 || w < 0 || w > 1) return;
            take((q.z + w * (q2.z - q.z)) - (p.z + t * (p2.z - p.z)));
        });
    }
    // 꿰뚫음 — 한쪽 모서리(3차원 선분)가 다른 쪽 삼각형을 **가로질러** 지난다: 두 끝점이 삼각형 평면의 양쪽에 있고(끝점이 면에 닿거나 선분이 면 안에
    // 누운 것은 닿음이다) 지나는 점이 삼각형 안 · 테두리 위다. 테두리를 넣는 까닭 — 같은 간격의 격자끼리 겹치면 지나는 점이 늘 삼각형 대각 위에
    // 떨어져(맞대 놓은 대칭 꼴) 안쪽만 보면 파고든 것을 못 본다
    auto pierce = [](const Vector3D& s0, const Vector3D& s1, const Vector3D& v0, const Vector3D& v1, const Vector3D& v2) {
        const Vector3D e1 = v1 - v0, e2 = v2 - v0, dir = s1 - s0;
        const Vector3D h = dir.cross(e2);
        const double det = e1.dot(h);
        if (std::fabs(det) <= 1e-12 * e1.magnitude() * e2.magnitude() * dir.magnitude()) return false;
        const double f = 1.0 / det;
        const Vector3D s = s0 - v0;
        const double uu = f * s.dot(h);
        const double eps = 1e-9;
        if (uu < -eps || uu > 1 + eps) return false;
        const Vector3D q = s.cross(e1);
        const double vv = f * dir.dot(q);
        if (vv < -eps || uu + vv > 1 + eps) return false;
        const double t = f * e2.dot(q);
        return t > eps && t < 1 - eps;
    };
    auto pierceSide = [&](const std::vector<std::pair<int, int>>& E, const std::unordered_map<int, P>& ME, const std::vector<Tri>& T,
                          const std::unordered_map<int, P>& MT, const Grid2& g, std::vector<int>& stamp, int& tick) {
        for (const auto& e : E) {
            if (out.pierced) return;
            const P& p = ME.at(e.first);
            const P& q = ME.at(e.second);
            g.visit(std::min(p.x, q.x), std::min(p.y, q.y), std::max(p.x, q.x), std::max(p.y, q.y), stamp, tick, [&](int k) {
                if (out.pierced) return;
                const auto& t = T[static_cast<size_t>(k)];
                if (pierce(p.p, q.p, MT.at(t.n[0]).p, MT.at(t.n[1]).p, MT.at(t.n[2]).p)) out.pierced = true;
            });
        }
    };
    pierceSide(EA, pa, TB, pb, gB, stampB, tickB);
    pierceSide(EB, pb, TA, pa, gA, stampA, tickA);
    if (out.faced) out.gap = std::max(0.0, best);
    return out;
}

// op 칸 하나 — assemble 설정 글(variants::opYaml)을 assemble 과 같은 리더로 읽어 처리 하나를 건다. 번호가 그대로인 형상 · 초기응력 처리만(warpage · bend ·
// squeeze · indent · wrap) — 계약 §7 의 번호가 바뀌는 처리와 그 밖의 처리는 거절. 리더가 본 모르는 칸도 거절한다(assemble 은 경고만 — 오타가 값 없이 지나간다)
bool runOp(ModelAssembler& a, const std::string& yaml, const std::string& configDir, std::string& why) {
    AssemblyConfigReader rd;
    AssemblyConfig cfg;
    try {
        cfg = rd.readString(yaml);
    } catch (const std::exception& ex) {
        why = std::string("op 를 assemble 처리로 읽지 못했다 — ") + ex.what();
        return false;
    }
    if (cfg.operations.size() != 1) { why = "op 가 처리 하나가 아니다"; return false; }
    const auto& op = cfg.operations[0];
    switch (op.type) {   // 꼴을 먼저 — 받지 않는 꼴이면 그 까닭이 첫째다
        case AssemblyOperation::WARPAGE:
        case AssemblyOperation::BEND:
        case AssemblyOperation::SQUEEZE:
        case AssemblyOperation::INDENT:
        case AssemblyOperation::WRAP:
            break;
        case AssemblyOperation::RESTACK:
        case AssemblyOperation::ELFORM:
        case AssemblyOperation::TET10_CONVERT:
        case AssemblyOperation::REFINE:
        case AssemblyOperation::DISCONNECT:
        case AssemblyOperation::CNRB2SOLID:
            why = "그 처리는 메시 번호가 바뀐다(계약 §7 목록 — restack · elform · convert · refine · disconnect · cnrb2solid …) — 반복 변수로 쓰지 않는다";
            return false;
        default:
            why = "op 칸은 warpage · bend · squeeze · indent · wrap 만 받는다(번호가 그대로인 형상 · 초기응력 처리)";
            return false;
    }
    if (!cfg.warnings.empty()) {
        why.clear();
        for (const auto& w : cfg.warnings) why += (why.empty() ? "" : " · ") + w;
        why = "op 에 모르는 칸이 있다 — " + why;
        return false;
    }
    bool ok = false;
    switch (op.type) {
        case AssemblyOperation::WARPAGE:
            if (op.warpage.debug) { why = "warpage 의 debug 는 곁 파일(진단 셋)을 쓴다 — op 칸에서는 빼라"; return false; }
            ok = a.applyWarpage(op.warpage, cfg.E, cfg.nu, configDir);
            break;
        case AssemblyOperation::BEND: ok = a.applyBend(op.bend, cfg.E, cfg.nu, configDir); break;
        case AssemblyOperation::SQUEEZE: ok = a.applySqueeze(op.squeeze, cfg.E, cfg.nu); break;
        case AssemblyOperation::INDENT: ok = a.applyIndent(op.indent, cfg.E, cfg.nu); break;
        case AssemblyOperation::WRAP: ok = a.applyWrap(op.wrap, cfg.E, cfg.nu); break;
        default: why = "op 꼴(내부)"; return false;
    }
    if (!ok) why = a.getErrorMessage();
    a.setDynainEmbed(true);   // 초기응력은 덱 한 파일에(후보 덱 하나 = 평가 사슬의 입력 하나)
    return ok;
}

}  // namespace

bool ModelAssembler::variantPrecheck(const std::vector<variants::Variable>& vars, const std::map<std::string, const variants::Basis*>& bases,
                                     variants::DeckFacts& facts, std::vector<Problem>& problems) const {
    const size_t before = problems.size();
    auto bad = [&](const std::string& kind, const std::string& d) { problems.push_back({kind, d}); };
    std::map<int, long long> elemCount;
    for (const auto& [eid, e] : baseMesh_.elements) {
        (void)eid;
        ++elemCount[e.partId];
    }
    auto pidOk = [&](const std::string& who, long long pid) {
        if (elemCount.count(static_cast<int>(pid))) return true;
        auto it = includeElemPidFile_.find(static_cast<int>(pid));
        if (it != includeElemPidFile_.end())
            bad("target_in_include", who + " — PID " + std::to_string(pid) + " 의 요소가 인클루드(" + it->second +
                                         ") 안에만 있다 — 주 덱만 고친다(flatten_includes: true 로 펼친 덱으로 돌리십시오)");
        else
            bad("target_missing", who + " — PID " + std::to_string(pid) + " 의 요소(솔리드 · 셸 · 두께 셸)가 덱에 없다");
        return false;
    };
    auto nodesOfPids = [&](const std::set<int>& pids) {
        std::set<int> s;
        for (const auto& [eid, e] : baseMesh_.elements) {
            (void)eid;
            if (pids.count(e.partId)) baseMesh_.forEachElementNode(e, [&](int nid) { s.insert(nid); });
        }
        return s;
    };
    const auto contacts = ct_parseContacts(rawLines_);
    const int deckFw = deckFieldWidth(rawLines_);
    // 이미 있는 *ELEMENT_MASS_PART(옵션 없음)의 PID — 주 덱 · 인클루드(같은 PID 에 둘이면 마지막만 쓴다 — Vol_I)
    std::map<int, std::string> massPid;
    auto scanMass = [&](const std::vector<std::string>& L, const std::string& where) {
        for (size_t i = 0; i < L.size(); ++i) {
            if (!deckscan::isKeywordLine(L[i])) continue;
            const std::string kw = deckscan::kwBare(deckscan::keywordToken(L[i]));
            if (kw != "*ELEMENT_MASS_PART") continue;
            const int w = keywordFieldWidth(L[i], deckFieldWidth(L)) == 20 ? 20 : 10;
            for (size_t j = i + 1; j < L.size() && !deckscan::isKeywordLine(L[j]); ++j) {
                if (!deckscan::isDataLine(L[j])) continue;
                const int pid = deckscan::fieldInt(deckscan::cardFields(L[j], w), 0);
                if (pid > 0) massPid.emplace(pid, where);
            }
        }
    };
    scanMass(rawLines_, "주 덱");
    for (const auto& f : incl_.files) scanMass(f.lines, f.path);

    for (const auto& v : vars) {
        const std::string who = "변수 " + v.name;
        if (v.kind == variants::VarKind::MorphBasis) {
            auto bi = bases.find(v.name);
            if (bi == bases.end() || !bi->second) continue;   // 짝 없는 기저는 부르기가 말했다
            const auto& b = *bi->second;
            std::set<int> pids;
            bool allPids = true;
            for (long long p : b.head.pids) {
                if (pidOk(who + "(기저 pids)", p)) pids.insert(static_cast<int>(p));
                else allPids = false;
            }
            if (!allPids) continue;
            const std::set<int> own = nodesOfPids(pids);
            std::vector<long long> missing, outside;
            for (size_t i = 0; i < b.field.node.size(); ++i) {
                const long long n = b.field.node[i];
                if (n > std::numeric_limits<int>::max() || !baseMesh_.getNode(static_cast<int>(n))) { missing.push_back(n); continue; }
                const bool moves = b.field.disp[3 * i] != 0 || b.field.disp[3 * i + 1] != 0 || b.field.disp[3 * i + 2] != 0;
                if (moves && !own.count(static_cast<int>(n))) outside.push_back(n);
            }
            if (!missing.empty())
                bad("basis_node_missing", who + " — 기저 변위장의 절점 " + idList(missing) + " 가 주 덱에 없다(이 덱의 기저가 아니거나 절점이 인클루드 안이다)");
            if (!outside.empty())
                bad("basis_outside_pids", who + " — 기저가 pids(" + idList(b.head.pids) + ") 밖 절점 " + idList(outside) +
                                              " 을 옮긴다 — 거절한다(사용자 결정 12-12 「묻는 것 여덟」 7)");
            continue;
        }
        std::set<int> pids;
        bool targetsOk = true;
        for (long long p : v.target.ids)
            if (v.target.kind == variants::Target::Kind::Pid || v.target.kind == variants::Target::Kind::Pids) {
                if (pidOk(who, p)) pids.insert(static_cast<int>(p));
                else targetsOk = false;
            }
        switch (v.param) {
            case variants::Param::ShellT: {
                std::set<int> secs;
                if (v.target.kind == variants::Target::Kind::SectionId) {
                    const int sec = static_cast<int>(v.target.ids[0]);
                    for (const auto& [pid, part] : baseMesh_.parts)
                        if (part.sectionId == sec && elemCount.count(pid)) pids.insert(pid);
                    if (pids.empty()) { bad("target_missing", who + " — SECID " + std::to_string(sec) + " 를 쓰는 파트(요소가 있는)가 주 덱에 없다"); break; }
                    facts.secid[v.name] = sec;
                    secs.insert(sec);
                } else if (!targetsOk) {
                    break;
                }
                bool ok = true;
                for (int p : pids) {
                    auto it = baseMesh_.parts.find(p);
                    if (it == baseMesh_.parts.end() || it->second.sectionId <= 0) {
                        bad("shell_t_section", who + " — PID " + std::to_string(p) + " 의 *PART(섹션)를 주 덱에서 찾지 못했다");
                        ok = false;
                        continue;
                    }
                    secs.insert(it->second.sectionId);
                    // 요소 꼴 — 셸(4 절점 · 3 절점)만. 두께 셸 · 솔리드는 절점 자리가 두께다
                    bool shell = true;
                    for (const auto& [eid, e] : baseMesh_.elements)
                        if (e.partId == p && (e.type != ElementType::QUAD4 || baseMesh_.thickShellIds.count(eid))) { shell = false; break; }
                    if (!shell) { bad("shell_t_not_shell", who + " — PID " + std::to_string(p) + " 는 셸만 든 파트가 아니다(두께 셸 · 솔리드는 절점 자리가 두께다)"); ok = false; }
                    // 요소 두께 카드 — 섹션 두께를 덮는다(Vol_I *ELEMENT_SHELL 주석)
                    long long thick = 0;
                    forEachGridCard(rawLines_, baseMesh_, [&](const GridCard& c) {
                        if (c.family != ElemFamily::SHELL || !c.thicknessCard || deckscan::fieldInt(c.f, 1) != p) return;
                        for (const double t : shellCardThickness(rawLines_, c))
                            if (t != 0.0) { ++thick; break; }   // 못 읽는 칸(NaN)도 0 이라 단정하지 않는다
                    });
                    if (thick) {
                        bad("shell_t_element_thickness", who + " — PID " + std::to_string(p) + " 셸 " + std::to_string(thick) +
                                                             " 개가 요소마다 두께(*ELEMENT_SHELL_THICKNESS · _BETA · _MCID)를 싣는다 — 섹션 두께가 먹지 않는다");
                        ok = false;
                    }
                }
                for (int sec : secs) {
                    std::array<double, 4> t{};
                    std::array<bool, 4> given{};
                    std::string why;
                    if (!readShellSectionT(sec, t, given, why)) { bad("shell_t_section", who + " — " + why); ok = false; continue; }
                    if (t[1] != t[0] || t[2] != t[0] || t[3] != t[0]) {
                        bad("shell_t_nonuniform", who + " — SECID " + std::to_string(sec) + " 의 T1 ~ T4(" + num(t[0]) + " · " + num(t[1]) + " · " + num(t[2]) +
                                                      " · " + num(t[3]) + ")가 고르지 않다 — 두께 하나로 바꿀 수 없다");
                        ok = false;
                    }
                }
                if (ok) facts.pids[v.name] = std::vector<int>(pids.begin(), pids.end());
                break;
            }
            case variants::Param::Friction: {
                std::vector<int> hit;
                for (size_t k = 0; k < contacts.size(); ++k) {
                    const auto& c = contacts[k];
                    if (v.target.kind == variants::Target::Kind::ContactId) {
                        if (c.hasId && c.idCid == v.target.ids[0]) hit.push_back(static_cast<int>(k));
                    } else {
                        auto trim = [](std::string s) {
                            s.erase(0, s.find_first_not_of(" \t"));
                            s.erase(s.find_last_not_of(" \t\r") + 1);
                            return s;
                        };
                        const std::string title = c.hasId ? trim(c.idTitle) : c.hasTitle ? trim(c.title) : std::string();
                        if (!title.empty() && title == v.target.title) hit.push_back(static_cast<int>(k));
                    }
                }
                if (hit.empty()) {
                    bool inIncl = false;
                    for (const auto& f : incl_.files)
                        for (const auto& c : ct_parseContacts(f.lines))
                            inIncl = inIncl || (v.target.kind == variants::Target::Kind::ContactId ? (c.hasId && c.idCid == v.target.ids[0])
                                                                                                    : (c.idTitle.find(v.target.title) != std::string::npos));
                    bad(inIncl ? "target_in_include" : "target_missing",
                        who + " — 접촉 " + v.target.text + (inIncl ? " 이 인클루드 안에만 있다 — 주 덱만 고친다" : " 을 주 덱에서 찾지 못했다(_ID 의 CID · 제목으로 찾는다)"));
                    break;
                }
                if (hit.size() > 1) { bad("contact_ambiguous", who + " — 접촉 " + v.target.text + " 이 " + std::to_string(hit.size()) + " 개다 — 하나만 가리키라"); break; }
                const auto& c = contacts[static_cast<size_t>(hit[0])];
                std::string type = c.type;
                if (type.find("TIED") != std::string::npos) {
                    bad("friction_tied", who + " — 접촉 " + v.target.text + " 은 " + c.fullKeyword + " 다(묶는 접촉 — FS 가 마찰이 아니다)");
                    break;
                }
                if (c.cardLine[1] < 0) { bad("friction_card2", who + " — 접촉 " + v.target.text + " 에 Card 2 가 없다"); break; }
                const std::string& l2 = rawLines_[static_cast<size_t>(c.cardLine[1])];
                if (l2.find(',') != std::string::npos || keywordFieldWidth(rawLines_[static_cast<size_t>(std::max(0, c.cardLine[0]))], deckFw) == 20 ||
                    deckFw == 20) {
                    bad("friction_format", who + " — 접촉 " + v.target.text + " 의 카드가 쉼표 꼴 · 20 칸 꼴이다 — 이 op 은 10 칸 고정폭만 고쳐 쓴다");
                    break;
                }
                if (c.fs < 0 || c.fs == 2) {
                    bad("friction_special", who + " — 접촉 " + v.target.text + " 의 FS 가 " + num(c.fs) +
                                                " 이다(Vol_I — -1 파트 마찰 · -2 마찰 표 · 2 압력 표) — 마찰 계수로 바꾸면 마찰 모델이 바뀐다");
                    break;
                }
                facts.contactIndex[v.name] = hit[0];
                break;
            }
            case variants::Param::AddMass: {
                if (!targetsOk) break;
                const int p = *pids.begin();
                auto it = massPid.find(p);
                if (it != massPid.end()) {
                    bad("add_mass_existing", who + " — PID " + std::to_string(p) + " 에 *ELEMENT_MASS_PART 가 이미 있다(" + it->second +
                                                 ") — 같은 PID 에 둘이면 마지막만 쓴다(Vol_I) · 앞 카드가 조용히 사라진다");
                    break;
                }
                facts.pids[v.name] = {p};
                break;
            }
            case variants::Param::Move:
            case variants::Param::Rotate:
                if (targetsOk) facts.pids[v.name] = std::vector<int>(pids.begin(), pids.end());
                break;
            case variants::Param::Gap: {
                std::set<int> other;
                bool ok = targetsOk;
                for (long long p : v.other.ids) {
                    if (pidOk(who + "(other)", p)) other.insert(static_cast<int>(p));
                    else ok = false;
                }
                if (!ok) break;
                const std::set<int> na = nodesOfPids(pids), nb = nodesOfPids(other);
                std::vector<int> common;
                std::set_intersection(na.begin(), na.end(), nb.begin(), nb.end(), std::back_inserter(common));
                if (!common.empty()) {
                    bad("gap_shared_nodes", who + " — 옮길 쪽과 상대가 절점 " + idList(common) + " 을 나눠 쓴다(붙어 있다) — 간격을 잴 수 없다");
                    break;
                }
                facts.pids[v.name] = std::vector<int>(pids.begin(), pids.end());
                facts.other[v.name] = std::vector<int>(other.begin(), other.end());
                break;
            }
            case variants::Param::Mat: {
                if (!targetsOk) break;
                std::map<std::string, int> keys;
                std::string dbPath, why;
                if (!matdbNameKeys(keys, dbPath, why)) { bad("mat_db", who + " — " + why); break; }
                std::map<std::string, int> mk;
                std::vector<std::string> unknown;
                for (const auto& c : v.choices) {
                    std::string low = c.s;
                    for (auto& ch : low) ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
                    auto it = keys.find(low);
                    if (it == keys.end()) unknown.push_back(c.s);
                    else mk[c.s] = it->second;
                }
                if (!unknown.empty()) {
                    std::string l;
                    for (const auto& u : unknown) l += (l.empty() ? "" : " · ") + u;
                    bad("mat_unknown", who + " — 번들 재질 DB(" + dbPath + ")에 없는 이름 " + l + " — 이름은 글자 그대로(대소문자 무시) · `matdb list` 로 보십시오");
                    break;
                }
                bool ok = true;
                for (int p : pids) {
                    const std::string w = variantPartWhy(p);
                    if (!w.empty()) { bad("mat_part", who + " — " + w); ok = false; }
                }
                if (!ok) break;
                facts.matKey[v.name] = mk;
                facts.pids[v.name] = std::vector<int>(pids.begin(), pids.end());
                break;
            }
            case variants::Param::Op: {
                // 가운데 값(기준이 있으면 기준)으로 한 번 걸어 본다 — 처리 꼴 · 칸 · 대상이 덱과 맞나(후보마다 같은 까닭으로 거절되지 않게)
                double x = v.hasBaseline ? variants::NormValue{v.baseline}.num() : 0.5 * (v.lo + v.hi);
                if (v.integer) x = std::floor(x + 0.5);
                std::string yaml, why;
                if (!variants::opYaml(v, x, yaml, why)) { bad("op_schema", who + " — " + why); break; }
                ModelAssembler probe = *this;
                if (!runOp(probe, yaml, facts.configDir, why)) { bad("op_refused", who + " — " + why + "(값 " + variants::pyFloatRepr(x) + " 으로 걸어 봄)"); break; }
                break;
            }
            case variants::Param::None:
                break;
        }
    }
    return problems.size() == before;
}

bool ModelAssembler::variantApply(const variants::Edits& e, variants::Outcome& out) {
    out = variants::Outcome{};
    // 1) 모프 기저의 합 — 절점마다 Σ (값 − 기준) / Δ × 변위장(지금 자리에 더한다)
    const auto snap = orthoSnapshot();
    if (!e.morph.empty()) {
        for (const auto& [nid, d] : e.morph) {
            const Vector3D x = posOf(baseMesh_, modifiedNodePositions_, nid);
            modifiedNodePositions_[nid] = Vector3D(x.x + d[0], x.y + d[1], x.z + d[2]);
        }
        rotateOrthoSince(snap, "deck_variants");
    }
    if (!e.morphVars.empty()) {
        double mx = 0;
        long long moved = 0;
        for (const auto& [nid, d] : e.morph) {
            const double m = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
            if (m > 0) ++moved;
            mx = std::max(mx, m);
        }
        std::string names;
        for (const auto& n : e.morphVars) names += (names.empty() ? "" : " · ") + n;
        out.changes.push_back(names + " — 기저 변위 절점 " + std::to_string(moved) + " · 최대 " + num(mx));
    }
    // 이웃과 나눠 쓰는 절점(follow — 옮기는 쪽을 따라간다) — 보고 한 줄
    auto sharedNote = [&](const std::set<int>& pids) {
        std::set<int> nodes;
        for (const auto& [eid, el] : baseMesh_.elements) {
            (void)eid;
            if (pids.count(el.partId)) baseMesh_.forEachElementNode(el, [&](int n) { nodes.insert(n); });
        }
        std::set<int> withPid;
        long long shared = 0;
        std::set<int> sharedNodes;
        for (const auto& [eid, el] : baseMesh_.elements) {
            (void)eid;
            if (pids.count(el.partId)) continue;
            bool touch = false;
            baseMesh_.forEachElementNode(el, [&](int n) {
                if (nodes.count(n)) { touch = true; sharedNodes.insert(n); }
            });
            if (touch) withPid.insert(el.partId);
        }
        shared = static_cast<long long>(sharedNodes.size());
        if (!shared) return std::string();
        return " · 이웃(PID " + idList(withPid) + ")과 나눠 쓰는 절점 " + std::to_string(shared) + " 은 함께 옮김(follow — 이웃 요소는 품질 관문)";
    };
    // 2) 옮김 — 정의 차례
    for (const auto& g : e.geo) {
        const std::set<int> pids(g.pids.begin(), g.pids.end());
        long long moved = 0;
        const Vector3D dir(g.dir[0], g.dir[1], g.dir[2]);
        if (g.kind == variants::Geo::Kind::Move) {
            if (!applyRigidTransform(pids, dir, 0.0, Vector3D(0, 0, 0), g.amount, &moved)) { out.why = g.var + " — " + errorMessage_; return false; }
            out.changes.push_back(g.var + " — PID " + idList(g.pids) + " 절점 " + std::to_string(moved) + " 을 (" + num(g.dir[0]) + ", " + num(g.dir[1]) + ", " +
                                  num(g.dir[2]) + ") 으로 " + num(g.amount) + " 옮김" + sharedNote(pids));
        } else if (g.kind == variants::Geo::Kind::Rotate) {
            const Vector3D piv(g.pivot[0], g.pivot[1], g.pivot[2]);
            if (!applyRigidTransform(pids, dir, g.amount, piv, 0.0, &moved)) { out.why = g.var + " — " + errorMessage_; return false; }
            out.changes.push_back(g.var + " — PID " + idList(g.pids) + " 절점 " + std::to_string(moved) + " 을 축 (" + num(g.dir[0]) + ", " + num(g.dir[1]) + ", " +
                                  num(g.dir[2]) + ") · 피벗 (" + num(g.pivot[0]) + ", " + num(g.pivot[1]) + ", " + num(g.pivot[2]) + ") 둘레로 " + num(g.amount) +
                                  "° 돌림" + sharedNote(pids));
        } else {
            const std::set<int> other(g.other.begin(), g.other.end());
            const auto TA = boundaryTris(baseMesh_, pids), TB = boundaryTris(baseMesh_, other);
            if (TA.empty() || TB.empty()) { out.why = g.var + " — 겉면을 짓지 못했다(" + (TA.empty() ? "옮길 쪽" : "상대") + ")"; return false; }
            // 크기 — 두 겉면 절점의 상자 대각
            Vector3D lo(1e300, 1e300, 1e300), hi(-1e300, -1e300, -1e300);
            for (const auto* T : {&TA, &TB})
                for (const auto& t : *T)
                    for (int n : t.n) {
                        const Vector3D x = posOf(baseMesh_, modifiedNodePositions_, n);
                        lo = Vector3D(std::min(lo.x, x.x), std::min(lo.y, x.y), std::min(lo.z, x.z));
                        hi = Vector3D(std::max(hi.x, x.x), std::max(hi.y, x.y), std::max(hi.z, x.z));
                    }
            const double L = std::max(1.0, (hi - lo).magnitude());
            const double tol = 1e-9 * L;
            const GapMeasure m0 = measureGap(baseMesh_, modifiedNodePositions_, TA, TB, dir, tol);
            if (m0.pierced) { out.why = g.var + " — 옮길 쪽(PID " + idList(g.pids) + ")과 상대(PID " + idList(g.other) + ")가 이미 서로 파고든다 — 간격을 잴 수 없다"; return false; }
            if (!m0.faced) {
                out.why = g.var + " — 방향 (" + num(g.dir[0]) + ", " + num(g.dir[1]) + ", " + num(g.dir[2]) + ") 으로 옮길 쪽(PID " + idList(g.pids) +
                          ") 앞에 상대(PID " + idList(g.other) + ")의 면이 없다 — 그 방향으로 마주 보지 않는다";
                return false;
            }
            const double shift = m0.gap - g.amount;
            if (!applyRigidTransform(pids, dir, 0.0, Vector3D(0, 0, 0), shift, &moved)) { out.why = g.var + " — " + errorMessage_; return false; }
            const GapMeasure m1 = measureGap(baseMesh_, modifiedNodePositions_, TA, TB, dir, tol);
            if (m1.pierced || !m1.faced || std::fabs(m1.gap - g.amount) > 1e-9 * L + 1e-12) {
                out.why = g.var + " — 목표 간격 " + num(g.amount) + " 까지 옮겼더니(" + num(shift) + ") " +
                          (m1.pierced ? std::string("상대와 서로 파고든다") : !m1.faced ? std::string("마주 보는 면이 없어졌다") : "간격이 " + num(m1.gap) + " 이다") +
                          " — 상대가 옮길 쪽을 감싸 뒤쪽 면에 닿는다 · 이 값은 짓지 않는다";
                return false;
            }
            out.changes.push_back(g.var + " — PID " + idList(g.pids) + " 와 상대 PID " + idList(g.other) + " 의 간격 " + num(m0.gap) + " → " + num(g.amount) + "(방향 (" +
                                  num(g.dir[0]) + ", " + num(g.dir[1]) + ", " + num(g.dir[2]) + ") 으로 " + num(shift) + " 옮김 · 절점 " + std::to_string(moved) + ")" +
                                  sharedNote(pids));
        }
    }
    // 2b) op 칸 — 번호가 그대로인 처리 하나씩(정의 차례 · 옮김 다음)
    for (const auto& o : e.op) {
        std::string why;
        if (!runOp(*this, o.yaml, o.configDir, why)) { out.why = o.var + " — " + why; return false; }
        out.changes.push_back(o.var + " — op 칸 " + o.field + " = " + variants::pyFloatRepr(o.value));
    }
    // 옮긴 절점 · 최대 변위
    for (const auto& [nid, y] : modifiedNodePositions_) {
        const Node* n = baseMesh_.getNode(nid);
        if (!n) continue;
        const double d = (y - n->position).magnitude();
        out.expectPos[nid] = {y.x, y.y, y.z};
        if (d > 0) ++out.nodesMoved;
        out.maxDisp = std::max(out.maxDisp, d);
    }
    // 3) 셸 두께 — 대상 PID 가 나눠 쓰는 섹션이면 대상만 사본으로(G2) · 그 섹션의 T1(과 글이 있던 T2 ~ T4)
    for (const auto& s : e.shellT) {
        std::set<int> secs;
        if (s.secid > 0) {
            secs.insert(s.secid);
        } else {
            std::map<int, int> before;
            for (int p : s.pids) before[p] = baseMesh_.parts[p].sectionId;
            if (!moveToSectionCopies(std::set<int>(s.pids.begin(), s.pids.end()), "deck_variants", true, {})) { out.why = s.var + " — " + errorMessage_; return false; }
            for (int p : s.pids) {
                const int now = baseMesh_.parts[p].sectionId;
                secs.insert(now);
                if (now != before[p]) out.expectPartSec[p] = now;
            }
        }
        std::string list;
        for (int sec : secs) {
            std::string why;
            if (!writeShellSectionT(sec, s.t, why)) { out.why = s.var + " — " + why; return false; }
            std::array<double, 4> t{};
            std::array<bool, 4> given{};
            if (!readShellSectionT(sec, t, given, why)) { out.why = s.var + " — " + why; return false; }
            out.expectShellT[sec] = t[0];
            list += (list.empty() ? "" : " · ") + std::string("SECID ") + std::to_string(sec);
        }
        out.changes.push_back(s.var + " — PID " + idList(s.pids) + " 셸 두께 " + num(s.t) + "(" + list +
                              (out.expectPartSec.empty() ? std::string() : " — 나눠 쓰던 섹션은 대상만 새 SECID 사본으로") + ")");
    }
    // 4) 접촉 FS — Card 2 첫 칸(10 칸 고정폭 · 사전 검사가 꼴을 보았다)
    if (!e.friction.empty()) {
        const auto contacts = ct_parseContacts(rawLines_);
        for (const auto& f : e.friction) {
            if (f.contact < 0 || static_cast<size_t>(f.contact) >= contacts.size()) { out.why = f.var + " — 접촉 차례가 덱과 다르다(내부)"; return false; }
            const auto& c = contacts[static_cast<size_t>(f.contact)];
            std::string text = kw_real(f.fs, 10);
            if (!ct_setCardField(rawLines_, c, 1, 0, text)) { out.why = f.var + " — 접촉 Card 2 를 고치지 못했다"; return false; }
            double back = 0;
            std::string t = text;
            t.erase(0, t.find_first_not_of(' '));
            carryover::realField(t, back);
            out.expectFs[f.contact] = back;
            out.changes.push_back(f.var + " — 접촉 " + (c.hasId ? "ID " + std::to_string(c.idCid) : "#" + std::to_string(f.contact + 1)) + " FS " + num(c.fs) + " → " + t);
        }
    }
    // 5) 재질 — 대상 파트만 새 MID 로 옮겨 번들 DB 재질 카드(matdb 엔진 · 질량 카드보다 앞 — 엔진은 덧붙인 블록과 합쳐 읽는다)
    for (const auto& m : e.mat) {
        std::map<int, int> nm;
        std::string why;
        if (!variantMaterial(m.pids, m.dbKey, nm, why)) { out.why = m.var + " — " + why; return false; }
        std::string mids;
        for (const auto& [p, mid] : nm) {
            out.expectPartMid[p] = mid;
            mids += (mids.empty() ? "" : " · ") + std::to_string(p) + " → MID " + std::to_string(mid);
        }
        out.changes.push_back(m.var + " — 재질 " + m.name + "(번들 DB 열쇠 " + std::to_string(m.dbKey) + " · matdb) · PID " + mids);
    }
    // 6) 질량 — *ELEMENT_MASS_PART 한 장(ADDMASS). 0 이면 카드를 넣지 않는다(Vol_I — FINMASS 가 0 이면 ADDMASS 는 0 보다 커야 한다)
    for (const auto& m : e.mass) {
        if (!(m.mass > 0)) {
            out.changes.push_back(m.var + " — PID " + std::to_string(m.pid) + " 더할 질량 0 — 카드를 넣지 않았다");
            continue;
        }
        std::string text = kw_real(m.mass, 10);
        char pid[16];
        std::snprintf(pid, sizeof pid, "%10d", m.pid);
        addedKeywordBlocks_.push_back("$\n$ === deck_variants — " + m.var + " ===\n*ELEMENT_MASS_PART\n$#      id   addmass   finmass      lcid       mwd\n" +
                                      std::string(pid) + text + "\n");
        std::string t = text;
        t.erase(0, t.find_first_not_of(' '));
        double back = 0;
        carryover::realField(t, back);
        out.expectMass[m.pid] = back;
        out.changes.push_back(m.var + " — *ELEMENT_MASS_PART PID " + std::to_string(m.pid) + " ADDMASS " + t);
    }
    return true;
}

bool ModelAssembler::variantVerify(const std::string& deckPath, variants::Outcome& out) const {
    Mesh after;
    try {
        KFileReader reader;
        after = reader.readFile(deckPath);
    } catch (const std::exception& ex) {
        out.why = "쓴 덱을 되읽지 못했다: " + std::string(ex.what());
        return false;
    }
    // 번호 집합 · 연결 — 절점 · 요소 번호와 요소의 PID · 절점이 기준과 같다
    if (after.nodes.size() != baseMesh_.nodes.size() || after.elements.size() != baseMesh_.elements.size()) {
        out.why = "되읽은 절점 · 요소 수가 기준과 다르다(절점 " + std::to_string(baseMesh_.nodes.size()) + " → " + std::to_string(after.nodes.size()) + " · 요소 " +
                  std::to_string(baseMesh_.elements.size()) + " → " + std::to_string(after.elements.size()) + ")";
        return false;
    }
    for (const auto& [nid, n] : baseMesh_.nodes) {
        (void)n;
        if (!after.nodes.count(nid)) { out.why = "되읽은 덱에 절점 " + std::to_string(nid) + " 이 없다"; return false; }
    }
    for (const auto& [eid, e] : baseMesh_.elements) {
        auto it = after.elements.find(eid);
        if (it == after.elements.end() || it->second.partId != e.partId) { out.why = "되읽은 덱의 요소 " + std::to_string(eid) + " 이 기준과 다르다(없음 · PID)"; return false; }
        std::vector<int> a, b;
        baseMesh_.forEachElementNode(e, [&](int n) { a.push_back(n); });
        after.forEachElementNode(it->second, [&](int n) { b.push_back(n); });
        if (a != b) { out.why = "되읽은 덱의 요소 " + std::to_string(eid) + " 의 절점이 기준과 다르다"; return false; }
    }
    // 자리 — 옮긴 절점은 기대 자리 · 나머지는 기준 그대로(칸 글의 반올림 안)
    auto [b0, b1] = baseMesh_.getBoundingBox();
    const double tol = 1e-6 * std::max(1.0, (b1 - b0).magnitude());
    long long off = 0;
    int firstOff = 0;
    for (const auto& [nid, n] : baseMesh_.nodes) {
        auto ex = out.expectPos.find(nid);
        const Vector3D want = ex != out.expectPos.end() ? Vector3D(ex->second[0], ex->second[1], ex->second[2]) : n.position;
        const double dev = (after.nodes.at(nid).position - want).magnitude();
        if (!(dev <= tol)) {   // NaN 도 어긋남이다
            if (!off) firstOff = nid;
            ++off;
        }
    }
    if (off) { out.why = "되읽은 절점 " + std::to_string(off) + " 개가 기대 자리와 다르다(첫 절점 " + std::to_string(firstOff) + " · 공차 " + num(tol) + ")"; return false; }
    // 품질 관문 — 옮긴 절점에 닿는 요소
    out.checked = out.inverted = out.flipped = 0;
    out.hasRatio = false;
    out.minRatio = 0;
    if (!out.expectPos.empty()) {
        for (const auto& [eid, e] : baseMesh_.elements) {
            bool touch = false;
            for (int i = 0; i < 8 && !touch; ++i) touch = out.expectPos.count(e.nodeIds[static_cast<size_t>(i)]) > 0;
            if (!touch) continue;
            std::array<Vector3D, 8> cb, ca;
            if (!cornersOf(baseMesh_, e, nullptr, cb) || !cornersOf(after, after.elements.at(eid), nullptr, ca)) continue;
            ++out.checked;
            if (e.type == ElementType::QUAD4 && !baseMesh_.thickShellIds.count(eid)) {
                Vector3D nb, na;
                const bool okB = shellNormal(cb, nb), okA = shellNormal(ca, na);
                if (okB && (!okA || nb.dot(na) <= 0)) ++out.flipped;
                continue;
            }
            if (!isSolid(e.type)) continue;
            const Jac jb = solidJac(e, cb), ja = solidJac(e, ca);
            if (jb.mn > 0 && !(ja.mn > 0)) ++out.inverted;
            if (ja.hasRatio && ja.mx > 0) {
                const double r = ja.mn / ja.mx;
                out.minRatio = out.hasRatio ? std::min(out.minRatio, r) : r;
                out.hasRatio = true;
            }
        }
        if (out.inverted || out.flipped) {
            out.why = "품질 관문 — " + (out.inverted ? "새로 뒤집힌 솔리드 " + std::to_string(out.inverted) + " 개(야코비안 ≤ 0)" : std::string()) +
                      (out.inverted && out.flipped ? " · " : "") + (out.flipped ? "법선이 뒤집힌(넓이 0 포함) 셸 " + std::to_string(out.flipped) + " 개" : std::string()) +
                      " — 이 후보의 덱을 쓰지 않는다";
            return false;
        }
    }
    // 카드 값 — 섹션 두께 · 파트 SECID · 접촉 FS · 질량
    if (!out.expectShellT.empty() || !out.expectPartSec.empty() || !out.expectFs.empty() || !out.expectMass.empty() || !out.expectPartMid.empty()) {
        ModelAssembler chk;
        if (!chk.loadRawOnly(deckPath)) { out.why = "쓴 덱의 줄을 다시 읽지 못했다: " + chk.getErrorMessage(); return false; }
        for (const auto& [pid, sec] : out.expectPartSec) {
            auto it = after.parts.find(pid);
            if (it == after.parts.end() || it->second.sectionId != sec) { out.why = "되읽은 PID " + std::to_string(pid) + " 의 SECID 가 " + std::to_string(sec) + " 이 아니다"; return false; }
        }
        if (!out.expectPartMid.empty()) {
            const auto defined = definedMaterialIds(chk.rawLines_);
            for (const auto& [pid, mid] : out.expectPartMid) {
                auto it = after.parts.find(pid);
                if (it == after.parts.end() || it->second.materialId != mid || !defined.count(mid)) {
                    out.why = "되읽은 PID " + std::to_string(pid) + " 의 MID 가 " + std::to_string(mid) + " 이 아니거나 그 재질 카드가 없다";
                    return false;
                }
            }
        }
        for (const auto& [sec, t] : out.expectShellT) {
            std::array<double, 4> got{};
            std::array<bool, 4> given{};
            std::string why;
            if (!chk.readShellSectionT(sec, got, given, why)) { out.why = "되읽은 덱의 " + why; return false; }
            for (double x : got)
                if (x != t) { out.why = "되읽은 SECID " + std::to_string(sec) + " 의 두께가 " + num(x) + " 이다(기대 " + num(t) + ")"; return false; }
        }
        if (!out.expectFs.empty()) {
            const auto cs = ct_parseContacts(chk.rawLines_);
            for (const auto& [k, fs] : out.expectFs) {
                if (static_cast<size_t>(k) >= cs.size() || cs[static_cast<size_t>(k)].fs != fs) {
                    out.why = "되읽은 접촉 #" + std::to_string(k + 1) + " 의 FS 가 기대(" + num(fs) + ")와 다르다";
                    return false;
                }
            }
        }
        if (!out.expectMass.empty()) {
            std::map<int, std::vector<double>> got;
            const auto& L = chk.rawLines_;
            for (size_t i = 0; i < L.size(); ++i) {
                if (!deckscan::isKeywordLine(L[i]) || deckscan::kwBare(deckscan::keywordToken(L[i])) != "*ELEMENT_MASS_PART") continue;
                const int w = keywordFieldWidth(L[i], deckFieldWidth(L)) == 20 ? 20 : 10;
                for (size_t j = i + 1; j < L.size() && !deckscan::isKeywordLine(L[j]); ++j) {
                    if (!deckscan::isDataLine(L[j])) continue;
                    const auto f = deckscan::cardFields(L[j], w);
                    double am = 0;
                    std::string s = f.size() > 1 ? f[1] : std::string();
                    s.erase(0, s.find_first_not_of(' '));
                    s.erase(s.find_last_not_of(" \r") + 1);
                    carryover::realField(s, am);
                    got[deckscan::fieldInt(f, 0)].push_back(am);
                }
            }
            for (const auto& [pid, m] : out.expectMass) {
                auto it = got.find(pid);
                if (it == got.end() || it->second.size() != 1 || it->second[0] != m) {
                    out.why = "되읽은 *ELEMENT_MASS_PART PID " + std::to_string(pid) + " 가 한 장 · ADDMASS " + num(m) + " 이 아니다";
                    return false;
                }
            }
        }
    }
    return true;
}

}  // namespace KooRemapper
