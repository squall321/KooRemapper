// refine 의 꼴 가르기 · 자식 격자(RefineForms.h) — 쐐기 · 피라미드 · 사면체를 n 등분한 격자점과 자식의 차례
#include "assembly/RefineForms.h"

#include <algorithm>
#include <map>
#include <set>

namespace KooRemapper {
namespace refineforms {

// 삼각 격자의 칸 — 세 꼭짓점의 정수 무게중심 좌표(합 n). 뒤집힌 칸은 부모의 점대칭 차례(변이 부모와 나란하고 부호만 반대)
std::vector<std::array<std::array<int, 3>, 3>> triangleCells(int n) {
    std::vector<std::array<std::array<int, 3>, 3>> out;
    for (int sum = n - 1; sum >= std::max(0, n - 2); --sum)   // 바로 선 칸 · 뒤집힌 칸
        for (int a = sum; a >= 0; --a)
            for (int b = sum - a; b >= 0; --b) {
                std::array<std::array<int, 3>, 3> cell{};
                for (int v = 0; v < 3; ++v) {
                    cell[static_cast<size_t>(v)] = {a, b, sum - a - b};
                    for (int k = 0; k < 3; ++k)
                        if ((sum == n - 1) == (k == v)) ++cell[static_cast<size_t>(v)][static_cast<size_t>(k)];
                }
                out.push_back(cell);
            }
    return out;
}

namespace {

using Ring = std::vector<int>;

// 고리의 a 에서 b 로 가는 모서리가 있나
bool hasEdge(const Ring& r, int a, int b) {
    for (size_t k = 0; k < r.size(); ++k)
        if (r[k] == a && r[(k + 1) % r.size()] == b) return true;
    return false;
}

// 정수 격자점(코너마다 분자)을 모아 가중으로 바꾼다 — 같은 점은 하나로
class Lattice {
public:
    explicit Lattice(int denominator) : den_(denominator) {}
    int at(const std::vector<int>& num) {
        auto it = index_.find(num);
        if (it != index_.end()) return it->second;
        const int k = static_cast<int>(points_.size());
        points_.push_back(num);
        index_[num] = k;
        return k;
    }
    // 코너 · 모서리 · 면 · 몸 안 차례로 다시 놓고(그 안은 코너 번호 · 첫 코너의 가중이 큰 차례) 자식의 번호를 고친다. ring — 사각 면의 고리 차례
    void finish(Pattern& p, const std::vector<std::array<int, 4>>& quads) const {
        std::vector<int> order(points_.size());
        for (size_t i = 0; i < order.size(); ++i) order[i] = static_cast<int>(i);
        auto corners = [&](int i) {
            std::vector<int> c;
            for (size_t k = 0; k < points_[static_cast<size_t>(i)].size(); ++k)
                if (points_[static_cast<size_t>(i)][k]) c.push_back(static_cast<int>(k));
            return c;
        };
        std::sort(order.begin(), order.end(), [&](int a, int b) {
            const auto ca = corners(a), cb = corners(b);
            if (ca.size() != cb.size()) return ca.size() < cb.size();
            if (ca != cb) return ca < cb;
            return points_[static_cast<size_t>(a)] > points_[static_cast<size_t>(b)];
        });
        std::vector<int> to(order.size());
        for (size_t i = 0; i < order.size(); ++i) {
            to[static_cast<size_t>(order[i])] = static_cast<int>(i);
            std::vector<int> c = corners(order[i]);
            if (c.size() == 4)
                for (const auto& q : quads) {
                    std::vector<int> s(q.begin(), q.end());
                    std::sort(s.begin(), s.end());
                    if (s == c) { c.assign(q.begin(), q.end()); break; }
                }
            Point w;
            for (int k : c) w.push_back({k, static_cast<double>(points_[static_cast<size_t>(order[i])][static_cast<size_t>(k)]) / den_});
            p.points.push_back(std::move(w));
        }
        for (auto& ch : p.children)
            for (int& q : ch.pts) q = to[static_cast<size_t>(q)];
    }

private:
    int den_;
    std::vector<std::vector<int>> points_;
    std::map<std::vector<int>, int> index_;
};

Pattern wedgePattern(int n) {
    Pattern p;
    Lattice g(n * n);
    auto at = [&](const std::array<int, 3>& t, int l) {
        std::vector<int> w(6, 0);
        for (size_t k = 0; k < 3; ++k) {
            w[k] = t[k] * (n - l);
            w[k + 3] = t[k] * l;
        }
        return g.at(w);
    };
    for (int l = 0; l < n; ++l)
        for (const auto& c : triangleCells(n))
            p.children.push_back({Form::Wedge, {at(c[0], l), at(c[1], l), at(c[2], l), at(c[0], l + 1), at(c[1], l + 1), at(c[2], l + 1)}});
    g.finish(p, {{0, 1, 4, 3}, {1, 2, 5, 4}, {2, 0, 3, 5}});
    return p;
}

// 응집 — 아래 면 · 위 면의 격자(shift — 위 면의 첫 코너). 자식은 아래 칸과 그 위 칸을 이은 한 겹
Pattern layerQuads(int n) {
    Pattern p;
    Lattice g(n * n);
    auto at = [&](int i, int j, size_t shift) {
        std::vector<int> w(8, 0);
        w[shift] = (n - i) * (n - j);
        w[shift + 1] = i * (n - j);
        w[shift + 2] = i * j;
        w[shift + 3] = (n - i) * j;
        return g.at(w);
    };
    for (int j = 0; j < n; ++j)
        for (int i = 0; i < n; ++i) {
            Child c{Form::Hex, {}};
            for (size_t shift : {size_t(0), size_t(4)})
                for (const auto& [a, b] : {std::pair<int, int>{0, 0}, {1, 0}, {1, 1}, {0, 1}}) c.pts.push_back(at(i + a, j + b, shift));
            p.children.push_back(std::move(c));
        }
    g.finish(p, {{0, 1, 2, 3}, {4, 5, 6, 7}});
    return p;
}

Pattern layerTriangles(int n) {
    Pattern p;
    Lattice g(n);
    for (const auto& c : triangleCells(n)) {
        Child ch{Form::Wedge, {}};
        for (size_t shift : {size_t(0), size_t(3)})
            for (const auto& t : c) {
                std::vector<int> w(6, 0);
                for (size_t k = 0; k < 3; ++k) w[shift + k] = t[k];
                ch.pts.push_back(g.at(w));
            }
        p.children.push_back(std::move(ch));
    }
    g.finish(p, {});
    return p;
}

Pattern tetPattern(int n) {
    Pattern p;
    Lattice g(n);
    using B = std::array<int, 4>;
    auto add = [&](const B& o, const std::array<B, 4>& d) {
        Child c{Form::Tet, {}};
        for (const auto& v : d) {
            std::vector<int> w(4);
            for (size_t k = 0; k < 4; ++k) w[k] = o[k] + v[k];
            c.pts.push_back(g.at(w));
        }
        p.children.push_back(std::move(c));
    };
    auto offsets = [](int sum) {
        std::vector<B> out;
        for (int a = sum; a >= 0; --a)
            for (int b = sum - a; b >= 0; --b)
                for (int c = sum - a - b; c >= 0; --c) out.push_back({a, b, c, sum - a - b - c});
        return out;
    };
    for (const auto& o : offsets(n - 1)) add(o, {{{1, 0, 0, 0}, {0, 1, 0, 0}, {0, 0, 1, 0}, {0, 0, 0, 1}}});
    // 팔면체 — 대각선 m03 – m12 둘레 넷
    const B m01 = {1, 1, 0, 0}, m02 = {1, 0, 1, 0}, m03 = {1, 0, 0, 1}, m12 = {0, 1, 1, 0}, m13 = {0, 1, 0, 1}, m23 = {0, 0, 1, 1};
    for (const auto& o : offsets(n - 2)) {
        add(o, {{m01, m12, m02, m03}});
        add(o, {{m01, m12, m03, m13}});
        add(o, {{m12, m23, m02, m03}});
        add(o, {{m12, m23, m03, m13}});
    }
    // 뒤집힌 것(1:3 부터) — 네 면의 가운데. 점대칭은 부피의 부호를 바꾸므로 앞 둘을 바꾼다
    if (n >= 3)
        for (const auto& o : offsets(n - 3)) add(o, {{{1, 0, 1, 1}, {0, 1, 1, 1}, {1, 1, 0, 1}, {1, 1, 1, 0}}});
    g.finish(p, {});
    return p;
}

Pattern pyramidPattern(int n) {
    Pattern p;
    // 층 l(밑면 0 … 꼭대기 n) · 그 층의 한 변은 m = n − l 칸 — 점 = (m/n)·쌍선형(i/m, j/m) + (l/n)·꼭대기. 분모는 층마다 다른 m² n 의 공배수
    int L = 1;
    for (int m = 1; m <= n; ++m) L *= m * m;
    Lattice g(L * n);
    auto at = [&](int l, int i, int j) {
        const int m = n - l;
        std::vector<int> w(5, 0);
        if (m > 0) {
            const int f = L * m / (m * m);   // (m/n) / m² = f / (L n)
            w[0] = (m - i) * (m - j) * f;
            w[1] = i * (m - j) * f;
            w[2] = i * j * f;
            w[3] = (m - i) * j * f;
        }
        w[4] = l * L;
        return g.at(w);
    };
    for (int l = 0; l < n; ++l) {
        const int m = n - l;
        for (int j = 0; j < m; ++j)
            for (int i = 0; i < m; ++i)
                p.children.push_back({Form::Pyramid, {at(l, i, j), at(l, i + 1, j), at(l, i + 1, j + 1), at(l, i, j + 1), at(l + 1, i, j)}});
        // 뒤집힌 것 — 위층 칸이 밑면 · 꼭대기는 아래층. 밑면은 변이 부모와 나란한 채(첫 변 부호 반대) 법선만 아래로
        for (int j = 0; j + 1 < m; ++j)
            for (int i = 0; i + 1 < m; ++i)
                p.children.push_back({Form::Pyramid, {at(l + 1, i + 1, j), at(l + 1, i, j), at(l + 1, i, j + 1), at(l + 1, i + 1, j + 1), at(l, i + 1, j + 1)}});
    }
    // 이웃한 두 칸 사이의 사면체 — 아래층의 나눠 쓴 변과 위층의 두 꼭대기
    for (int l = 0; l < n; ++l) {
        const int m = n - l;
        for (int j = 0; j < m; ++j)
            for (int i = 0; i + 1 < m; ++i)
                p.children.push_back({Form::Tet, {at(l + 1, i, j), at(l + 1, i + 1, j), at(l, i + 1, j), at(l, i + 1, j + 1)}});
        for (int j = 0; j + 1 < m; ++j)
            for (int i = 0; i < m; ++i)
                p.children.push_back({Form::Tet, {at(l, i, j + 1), at(l, i + 1, j + 1), at(l + 1, i, j + 1), at(l + 1, i, j)}});
    }
    g.finish(p, {{0, 1, 2, 3}});
    return p;
}

}  // namespace

Shape classify(const std::array<int, 8>& n) {
    Shape s;
    std::vector<int> u;   // 고유 절점 — 칸 차례
    for (int v : n) {
        if (v <= 0) return s;
        if (std::find(u.begin(), u.end(), v) == u.end()) u.push_back(v);
    }
    auto done = [&](Form f, std::vector<int> corner) {
        s.form = f;
        s.corner = std::move(corner);
        for (size_t k = 0; k < 8; ++k)
            s.slot[k] = static_cast<int>(std::find(s.corner.begin(), s.corner.end(), n[k]) - s.corner.begin());
        return s;
    };
    if (u.size() == 8) return done(Form::Hex, u);
    // 매뉴얼 표준 사면체 N1 N2 N3 N4 N4 N4 N4 N4 — 넷째 칸까지 접혀 k- 면이 네 점이라 아래의 닫힌 다면체 셈으로는 사면체가 아니다(약속으로 안다)
    if (u.size() == 4 && std::all_of(n.begin() + 3, n.end(), [&](int v) { return v == n[3]; })) return done(Form::Tet, u);
    if (u.size() < 4 || u.size() > 6) return s;

    // 육면체 여섯 면(바깥 감김)의 고리에서 이어진 같은 절점을 걷는다 — 셋 미만이면 접혀 없어진 면
    static const int kHexFaces[6][4] = {{0, 4, 7, 3}, {1, 2, 6, 5}, {0, 1, 5, 4}, {3, 7, 6, 2}, {0, 3, 2, 1}, {4, 5, 6, 7}};
    std::vector<Ring> tri, quad;
    std::map<std::pair<int, int>, int> edges;   // 향한 모서리
    for (const auto& f : kHexFaces) {
        Ring r;
        for (int k : f)
            if (r.empty() || r.back() != n[static_cast<size_t>(k)]) r.push_back(n[static_cast<size_t>(k)]);
        while (r.size() > 1 && r.front() == r.back()) r.pop_back();
        if (r.size() < 3) continue;
        if (std::set<int>(r.begin(), r.end()).size() != r.size()) return s;   // 꼬인 면
        for (size_t k = 0; k < r.size(); ++k) ++edges[{r[k], r[(k + 1) % r.size()]}];
        (r.size() == 3 ? tri : quad).push_back(r);
    }
    for (const auto& kv : edges)   // 닫힌 다면체 — 모서리마다 서로 거꾸로 가는 면 둘
        if (kv.second != 1 || !edges.count({kv.first.second, kv.first.first})) return s;
    auto rank = [&](int v) { return std::find(u.begin(), u.end(), v) - u.begin(); };

    if (u.size() == 4 && tri.size() == 4 && quad.empty()) {
        std::vector<int> c = u;
        bool outward = false;   // (0 1 2) 가 바깥 감김이면 법선이 3 의 반대쪽 — 1 · 2 를 바꾼다
        for (const auto& r : tri) outward = outward || (hasEdge(r, c[0], c[1]) && hasEdge(r, c[1], c[2]) && hasEdge(r, c[2], c[0]));
        if (outward) std::swap(c[1], c[2]);
        return done(Form::Tet, c);
    }
    if (u.size() == 5 && tri.size() == 4 && quad.size() == 1) {
        const Ring& q = quad[0];
        int apex = 0;
        for (int v : u)
            if (std::find(q.begin(), q.end(), v) == q.end()) apex = v;
        for (const auto& r : tri)
            if (std::find(r.begin(), r.end(), apex) == r.end()) return s;
        size_t k0 = 0;
        for (size_t k = 1; k < 4; ++k)
            if (rank(q[k]) < rank(q[k0])) k0 = k;
        return done(Form::Pyramid, {q[k0], q[(k0 + 3) % 4], q[(k0 + 2) % 4], q[(k0 + 1) % 4], apex});   // 바깥 감김을 뒤집는다
    }
    if (u.size() == 6 && tri.size() == 2 && quad.size() == 3) {
        const size_t f = std::min({rank(tri[0][0]), rank(tri[0][1]), rank(tri[0][2])}) == 0 ? 0 : 1;   // 첫 칸이 든 삼각이 앞
        const Ring& a = tri[f];
        const Ring& b = tri[1 - f];
        const size_t k0 = static_cast<size_t>(std::find(a.begin(), a.end(), u[0]) - a.begin());
        if (k0 == 3) return s;
        std::vector<int> c = {a[k0], a[(k0 + 2) % 3], a[(k0 + 1) % 3]};   // 바깥 감김을 뒤집는다 — 법선이 맞은편 삼각 쪽
        for (size_t k = 0; k < 3; ++k) {
            int mate = 0, found = 0;
            for (int v : b)
                if (edges.count({c[k], v})) { mate = v; ++found; }
            if (found != 1) return s;
            c.push_back(mate);
        }
        if (std::set<int>(c.begin(), c.end()).size() != 6) return s;
        return done(Form::Wedge, c);
    }
    return s;
}

Shape layerShape(const std::array<int, 8>& n) {
    Shape s;
    for (int v : n) if (v <= 0) return s;
    // 접힌 자리 — 이웃한 두 칸이 같은 자리 k(k · k+1). 한 면에 하나를 넘거나 마주 보는 칸이 같으면 꼴이 아니다
    auto fold = [&](size_t base) {
        int at = -1;
        for (size_t k = 0; k < 4; ++k) {
            if (n[base + k] == n[base + (k + 2) % 4]) return -2;
            if (n[base + k] != n[base + (k + 1) % 4]) continue;
            if (at >= 0) return -2;
            at = static_cast<int>(k);
        }
        return at;
    };
    const int k = fold(0);
    if (k == -2 || k != fold(4)) return s;
    // 위아래는 짝끼리만 같을 수 있다(균열 끝) — 다른 짝의 절점이 같으면 꼬인 요소다
    for (size_t a = 0; a < 4; ++a)
        for (size_t b = 0; b < 4; ++b)
            if (n[a] == n[4 + b] && n[a] != n[4 + a] && n[b] != n[4 + b]) return s;
    s.form = k < 0 ? Form::Hex : Form::Wedge;
    const int per = k < 0 ? 4 : 3;
    for (size_t base : {size_t(0), size_t(4)})
        for (size_t q = 0; q < 4; ++q) {
            const bool folded = k >= 0 && static_cast<int>(q) == (k + 1) % 4;   // 앞 칸과 같은 절점
            if (!folded) s.corner.push_back(n[base + q]);
        }
    for (size_t q = 0, c = 0; q < 4; ++q) {
        const bool folded = k >= 0 && static_cast<int>(q) == (k + 1) % 4;
        const int own = folded && q == 0 ? per - 1 : folded ? static_cast<int>(c) - 1 : static_cast<int>(c++);   // k = 3 이면 첫 칸이 넷째 칸과 같다
        s.slot[q] = own;
        s.slot[q + 4] = own + per;
    }
    return s;
}

const std::vector<std::vector<int>>& faces(Form form) {
    static const std::vector<std::vector<int>> hex = {{0, 1, 2, 3}, {4, 5, 6, 7}, {0, 1, 5, 4}, {1, 2, 6, 5}, {2, 3, 7, 6}, {3, 0, 4, 7}},
        wedge = {{0, 1, 2}, {3, 4, 5}, {0, 1, 4, 3}, {1, 2, 5, 4}, {2, 0, 3, 5}}, pyramid = {{0, 1, 2, 3}, {0, 1, 4}, {1, 2, 4}, {2, 3, 4}, {3, 0, 4}},
        tet = {{0, 1, 2}, {0, 1, 3}, {1, 2, 3}, {2, 0, 3}}, none;
    switch (form) {
        case Form::Hex: return hex;
        case Form::Wedge: return wedge;
        case Form::Pyramid: return pyramid;
        case Form::Tet: return tet;
        case Form::Unknown: break;
    }
    return none;
}

std::vector<std::pair<int, int>> cornerEdges(const std::array<int, 8>& n) {
    using E = std::pair<size_t, size_t>;
    static const std::vector<E> kHex = {{0, 1}, {1, 2}, {2, 3}, {3, 0}, {4, 5}, {5, 6}, {6, 7}, {7, 4}, {0, 4}, {1, 5}, {2, 6}, {3, 7}};
    static const std::map<Form, std::vector<E>> kForm = {
        {Form::Tet, {{0, 1}, {0, 2}, {0, 3}, {1, 2}, {1, 3}, {2, 3}}},
        {Form::Pyramid, {{0, 1}, {1, 2}, {2, 3}, {3, 0}, {0, 4}, {1, 4}, {2, 4}, {3, 4}}},
        {Form::Wedge, {{0, 1}, {1, 2}, {2, 0}, {3, 4}, {4, 5}, {5, 3}, {0, 3}, {1, 4}, {2, 5}}}};
    const Shape s = classify(n);
    const auto it = kForm.find(s.form);
    std::vector<std::pair<int, int>> out;
    for (const auto& e : it == kForm.end() ? kHex : it->second) {
        const int a = it == kForm.end() ? n[e.first] : s.corner[e.first], b = it == kForm.end() ? n[e.second] : s.corner[e.second];
        if (a > 0 && b > 0 && a != b) out.push_back({std::min(a, b), std::max(a, b)});
    }
    std::sort(out.begin(), out.end());
    out.erase(std::unique(out.begin(), out.end()), out.end());
    return out;
}

Pattern pattern(Form form, int ratio) {
    if (ratio < 2) return Pattern();
    switch (form) {
        case Form::Wedge: return wedgePattern(ratio);
        case Form::Pyramid: return pyramidPattern(ratio);
        case Form::Tet: return tetPattern(ratio);
        case Form::Hex:
        case Form::Unknown: return Pattern();
    }
    return Pattern();
}

Pattern layerPattern(Form form, int ratio) {
    if (ratio < 2) return Pattern();
    return form == Form::Hex ? layerQuads(ratio) : form == Form::Wedge ? layerTriangles(ratio) : Pattern();
}

}  // namespace refineforms
}  // namespace KooRemapper
