// 솔리드의 자유면을 윗면 · 아랫면 · 옆면으로 가른다 — extract-surface(단독 · assemble)와 replace 의 simple_bent 가 같이 쓴다
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include "core/Element.h"
#include "core/Vector3D.h"

namespace KooRemapper {
namespace surfacesides {

// 한 요소만 가진 면(자유면) 하나
struct FreeFace {
    std::array<int, 4> winding{};
    Vector3D inside;     // 그 면을 가진 요소의 중심 — 면 꼭짓점 차례에 기대지 않고 법선을 바깥으로 맞춘다
    int pid = 0;
    ElementType type = ElementType::HEX8;
    int side = 0;        // classify 가 적는다 — 1 윗면(+z) · -1 아랫면(-z) · 0 옆면
    bool rim = false;    // 윗면(아랫면)에 두었지만 판의 끝 벽이다 — 윗면과 아랫면을 잇는데 그 쪽을 15° 안으로 본다(그릇의 테 · 90° 로 휜 판의 끝)
};

// 요소의 중심(있는 절점의 평균)
template <class Nodes, class PosOf>
Vector3D centerOf(const Nodes& nodeIds, const PosOf& pos) {
    Vector3D c(0, 0, 0);
    int n = 0;
    for (int nid : nodeIds)
        if (nid > 0) { c += pos(nid); ++n; }
    return n ? c / static_cast<double>(n) : c;
}

// 45° 넘게 기울어 윗면과 옆면을 가르지 못한 파트 — 그 쪽을 보는 면을 모두 담았다. unsure 면 파트는 멀쩡하고, 옆벽인지 둥글린 자리인지 가리지 못한 면이 남았다(45° 넘게 기울인 둥글린 판도 그렇다)
struct Tilted {
    int pid = 0, side = 0;
    size_t all = 0, steep = 0;   // 담은 면 · 그 가운데 축에서 45° 넘게 기운 면(unsure 면 가리지 못한 면)
    bool unsure = false;
};

// 자유면이 이루는 겉면 — 면마다 바깥 단위 법선(넓이가 없는 면 · 셸은 0) · 넓이 · 모서리를 나눠 가진 면과 그 모서리의 길이
struct Skin {
    std::vector<Vector3D> n;
    std::vector<double> area;
    std::vector<std::vector<std::pair<size_t, double>>> near;
};

// classify 의 ② 가 딸려 담은 옆벽을 골라 wall 에 적는다(2026-12-26 — 옆벽이 1° 만 벌어져 있어도 둥글린 모서리에서 벽까지 45° 넘게 꺾이는 자리가 없어, 위 모서리를
// 둥글린 상자의 옆벽이 모두 윗면으로 나갔다). 각도 하나로는 가르지 못한다 — 80° 로 휜 판의 비탈은 윗면이고 10° 벌어진 옆벽은 옆면이다. 그래서 자리와 너비를 본다.
//   옆벽은 반대쪽 본면에 닿는다. 닿은 줄에서 올라가며 띠를 나눈다 — 띠는 들린 각(수평에서 그 쪽으로 든 각)이 씨와 4° 안인 면들이다. 벽의 띠는 그 위 띠보다 넓고
//   2.4 배 넘게 덜 굽었다(너비 ÷ 위 띠로 꺾인 각). 둥글림 · 공 · 휜 판은 띠마다 비슷해 남는다. 위로 28° 넘게 꺾이면 모따기라 1.5 배로 본다
//   그보다 낮은 벽은 둥글림의 한 띠와 가려지지 않아 그대로 두고 doubt 에 적는다(꺾이는 차례로 골라 뺐더니 둥글린 사다리꼴의 비탈 · 짧은 다리 · 거친 돔 · 컵의 바깥 벽을 뺐다)
//   core 는 면이 딸린 본면(①), wide 는 본면의 위에서 본 넓이, legs 는 꺾은 판 다리의 끝인 본면, mids 는 면의 가운데. 거의 벽인데 못 미친 자리 · 둥글림보다 낮은 벽 · 둥글림치고 너무 곧은 자리 · 한 띠에서 일부만 벽인 자리는 doubt 에 적는다
inline void findWalls(const Skin& k, const std::vector<FreeFace>& faces, const std::vector<int>& core, const std::vector<double>& wide, const std::vector<char>& legs,
                      const std::vector<Vector3D>& mids, std::vector<char>& wall, std::vector<char>& doubt) {
    const double deg = 3.14159265358979323846 / 180.0;
    const double smooth = std::cos(44.0 * deg), onto = std::cos(50.0 * deg), sector = std::cos(30.0 * deg);
    const size_t N = faces.size();
    auto turn = [&](size_t a, size_t b) { return k.n[a].dot(k.n[b]); };
    auto angle = [&](size_t a, size_t b) { return std::acos(std::max(-1.0, std::min(1.0, turn(a, b)))) / deg; };
    // 같은 쪽으로 이어진 면들에서 가장 넓은 본면의 넷째 몫이 안 되는 본면과 꺾은 판 다리의 끝(legs)은 판의 끝 띠다 — 반대쪽으로 치지 않는다
    // (2026-12-28 — 폭이 두께의 두 배쯤인 평판 끝을 60 ~ 88° 로 꺾으면 다리의 끝이 반대쪽 본면으로 보여, 거기 닿은 다리가 말없이 옆벽으로 빠졌다)
    // 넓은 본면과 1° 안에서 나란하고 그보다 바깥으로 나왔으면 끝 띠가 아니라 발바닥이다 — 꺾은 다리의 끝은 다리가 덜 꺾인 만큼 기운다(발바닥을 끝으로 치면 안쪽 벽의 구배가 큰
    // 발의 바깥 벽이 윗면에 남았다). 나란해도 본면보다 안쪽에 있으면 거친 모따기의 모퉁이 조각이다 — 발바닥으로 치면 거기 닿은 모따기가 옆벽으로 빠진다
    std::vector<char> rim = legs, seen(N, 0);
    std::vector<size_t> order;
    std::vector<Vector3D> face(wide.size(), Vector3D(0, 0, 0)), middle = face;   // 본면이 보는 쪽 · 본면의 가운데
    std::vector<double> flat(wide.size(), 0.0);                   // 본면의 넓이
    for (size_t i = 0; i < N; ++i)
        if (faces[i].side != 0) {
            order.push_back(i);
            if (std::abs(k.n[i].z) >= smooth) { face[core[i]] += k.n[i] * k.area[i]; middle[core[i]] += mids[i] * k.area[i]; flat[core[i]] += k.area[i]; }
        }
    for (size_t c = 0; c < wide.size(); ++c)
        if (flat[c] > 0.0) { face[c] = face[c].normalized(); middle[c] = middle[c] / flat[c]; }
    std::stable_sort(order.begin(), order.end(), [&](size_t a, size_t b) { return wide[core[a]] > wide[core[b]]; });
    for (size_t i0 : order) {
        if (seen[i0]) continue;
        std::vector<size_t> group{i0};
        seen[i0] = 1;
        for (size_t q = 0; q < group.size(); ++q) {
            const int c = core[group[q]], main = core[i0];
            if (wide[c] < 0.25 * wide[main] && (face[c].dot(face[main]) < std::cos(1.0 * deg) || (middle[c] - middle[main]).dot(face[main]) < 0.01 * std::sqrt(flat[c]))) rim[c] = 1;
            for (const auto& [j, len] : k.near[group[q]])
                if (!seen[j] && faces[j].side == faces[i0].side) { seen[j] = 1; group.push_back(j); }
        }
    }
    std::vector<double> lift(N, 0.0), from(N, 0.0);   // 들린 각(°) · 띠를 낳은 씨의 들린 각
    std::vector<int> mark(N, 0);                      // 이 걸음에서 이미 센 면
    int walk = 0;
    for (const int s : {1, -1}) {
        for (size_t i = 0; i < N; ++i) lift[i] = std::asin(std::max(-1.0, std::min(1.0, s * k.n[i].z))) / deg;
        auto steep = [&](size_t i) { return lift[i] < 46.0; };
        std::vector<char> low(N, 0), foot(N, 0);      // 반대쪽(끝 띠는 뺀다)과 거기서 매끄럽게 이어진 옆면 · 거기에 닿은 가파른 면
        std::vector<size_t> todo;
        for (size_t i = 0; i < N; ++i)
            if (faces[i].side == -s && !rim[core[i]]) { low[i] = 1; todo.push_back(i); }
        for (size_t q = 0; q < todo.size(); ++q)
            for (const auto& [j, len] : k.near[todo[q]])
                if (!low[j] && faces[j].side == 0 && turn(todo[q], j) > smooth) { low[j] = 1; todo.push_back(j); }
        auto eachBelow = [&](size_t i, auto&& fn) {
            for (const auto& [j, len] : k.near[i])
                if (low[j] && (faces[j].side == -s || turn(i, j) > smooth)) fn(j, len);
        };
        for (size_t i = 0; i < N; ++i)
            if (faces[i].side == s && steep(i)) eachBelow(i, [&](size_t, double) { foot[i] = 1; });
        // 각진 모서리만 넘어 딸려 온 무리 — 매끄럽게 이어진 면이 모두 35° 안이면 통째로 벽이다
        std::vector<char> done(N, 0);
        std::fill(seen.begin(), seen.end(), 0);
        for (size_t i0 = 0; i0 < N; ++i0) {
            if (seen[i0] || faces[i0].side != s || lift[i0] > 35.0) continue;
            std::vector<size_t> group{i0};
            seen[i0] = 1;
            bool lies = false, stands = false;
            for (size_t q = 0; q < group.size(); ++q) {
                stands |= foot[group[q]] != 0;
                for (const auto& [j, len] : k.near[group[q]]) {
                    if (faces[j].side != s || !(turn(group[q], j) > onto)) continue;
                    if (lift[j] > 35.0) lies = true;
                    else if (!seen[j]) { seen[j] = 1; group.push_back(j); }
                }
            }
            if (!lies && stands)
                for (size_t i : group) wall[i] = done[i] = 1;
        }
        std::vector<std::pair<int, size_t>> at;       // (절점, 닿은 면) — 절점을 나눈 면끼리 한 줄로 잇는다
        for (size_t i = 0; i < N; ++i)
            if (foot[i] && !done[i])
                for (int nid : faces[i].winding)
                    if (nid > 0) at.push_back({nid, i});
        std::sort(at.begin(), at.end());
        for (size_t i0 = 0; i0 < N; ++i0) {
            if (!foot[i0] || done[i0] || wall[i0]) continue;   // 앞 줄이 이미 벽이라 한 자리에서는 다시 오르지 않는다
            auto beside = [&](size_t j) {             // 방위가 줄의 첫 면에서 30° 안
                const Vector3D &a = k.n[i0], &b = k.n[j];
                return a.x * b.x + a.y * b.y > sector * std::hypot(a.x, a.y) * std::hypot(b.x, b.y);
            };
            // 씨에서 매끄럽게 이어진, 들린 각이 씨와 4° 안인 면. 누운 띠는 견줄 만큼만 센다
            auto grow = [&](const std::vector<size_t>& seeds, auto&& mine, double enough) {
                std::vector<size_t> g;
                for (size_t i : seeds)
                    if (mark[i] != walk && mine(i)) { mark[i] = walk; from[i] = lift[i]; g.push_back(i); }
                double sum = 0.0;
                for (size_t q = 0; q < g.size(); ++q) {
                    sum += k.area[g[q]];
                    if (sum > enough && !steep(g[q])) break;
                    for (const auto& [j, len] : k.near[g[q]]) {
                        if (mark[j] == walk || !mine(j) || !(turn(g[q], j) > smooth) || std::abs(lift[j] - from[g[q]]) > 4.0 || (steep(j) && !beside(j))) continue;
                        mark[j] = walk;
                        from[j] = from[g[q]];
                        g.push_back(j);
                    }
                }
                return g;
            };
            std::vector<size_t> line{i0}, under;
            done[i0] = 1;
            double length = 0.0, corner = 0.0;        // 닿은 모서리의 길이 · 거기서 꺾인 각
            for (size_t q = 0; q < line.size(); ++q) {
                const size_t i = line[q];
                eachBelow(i, [&](size_t j, double len) {
                    length += len;
                    corner += len * angle(i, j);
                    if (turn(i, j) > smooth) under.push_back(j);
                });
                for (int nid : faces[i].winding)
                    for (auto it = std::lower_bound(at.begin(), at.end(), std::make_pair(nid, size_t{0})); nid > 0 && it != at.end() && it->first == nid; ++it)
                        if (!done[it->second] && turn(i, it->second) > smooth && beside(it->second)) { done[it->second] = 1; line.push_back(it->second); }
            }
            if (!(length > 0.0)) continue;
            corner /= length;
            double below = 0.0;                       // 벽이 반대쪽 것일 수도 있다 — 그 아래 띠의 너비
            ++walk;
            for (size_t i : grow(under, [&](size_t j) { return faces[j].side != s && std::abs(lift[j]) < 46.0; }, 1e300)) below += k.area[i] / length;
            struct Band { std::vector<size_t> faces; double width = 0.0, lift = 0.0, bend = 0.0, flat = 0.0; bool steep = false; };
            std::vector<Band> bands;
            std::vector<size_t> seeds = line;
            double across = length, came = corner;    // 띠로 넘어온 모서리의 길이 · 거기서 꺾인 각
            ++walk;
            while (true) {
                Band b;
                b.faces = grow(seeds, [&](size_t j) { return faces[j].side == s; }, bands.empty() ? 1e300 : 1.01 * bands.back().width * across);
                double all = 0.0, up = 0.0, over = 0.0;
                for (size_t i : b.faces) { all += k.area[i]; b.lift += k.area[i] * lift[i]; if (steep(i)) up += k.area[i]; }
                if (!(all > 0.0)) break;
                b.lift /= all;
                b.steep = up > all / 2;
                std::vector<size_t> next;
                for (size_t i : b.faces)
                    for (const auto& [j, len] : k.near[i])
                        if (mark[j] != walk && faces[j].side == s && turn(i, j) > onto && lift[j] > from[i] + 4.0) {
                            over += len;
                            b.bend += len * (b.steep ? lift[j] - from[i] : angle(i, j));
                            next.push_back(j);
                        }
                b.width = all / std::max(across, over);
                if (over > 0.0) b.bend /= over;
                b.flat = b.width / std::max(over > 0.0 ? b.bend : came, 1e-9);
                bands.push_back(b);
                if (!(over > 0.0) || !b.steep) break;
                seeds = next;
                across = over;
                came = b.bend;
            }
            if (bands.empty()) continue;
            int top = -1, nearly = -1;                // 벽인 띠 가운데 가장 높은 것 · 거의 벽인 것
            for (size_t i = 0; i + 1 < bands.size(); ++i) {
                const Band &b = bands[i], &c = bands[i + 1];
                double rest = 0.0;
                for (size_t j = i + 1; j < bands.size(); ++j) rest += bands[j].steep ? bands[j].width : 0.0;
                if (!b.steep || b.lift > 41.0 || b.width * 1.3 < below || !(b.width > 1.3 * c.width && b.width > 0.5 * rest)) continue;
                if (b.flat > (b.bend >= 28.0 ? 1.5 : 2.4) * c.flat) top = static_cast<int>(i);
                else if (b.flat > 2.0 * c.flat) nearly = static_cast<int>(i);
            }
            // 각진 밑모서리에서 고르게 이으면 수직을 3° 넘게 지난다 — 굽은 면의 첫 조각일 수 없다(벽보다 큰 모따기)
            if (top < 0 && corner > 50.0 && bands.size() > 1 && bands[0].lift - bands[0].bend / 2 < -3.0) top = 0;
            double tall = 0.0, flat = 0.0;            // 남은 가파른 면의 옆에서 본 넓이 · 위에서 본 넓이 — 둥글림이면 2.4 ~ 2.6 배다
            bool main = false;
            for (int i = 0; i < static_cast<int>(bands.size()); ++i) {
                for (size_t f : bands[i].faces)
                    if (i <= top) wall[f] = 1;
                    else if (bands[i].steep && steep(f)) { tall += k.area[f] * std::hypot(k.n[f].x, k.n[f].y); flat += k.area[f] * s * k.n[f].z; }
                main |= i > top && bands[i].steep && bands[i].width * 1.3 >= below;
            }
            // 둥글림보다 낮은 벽인가 — 벽에서는 둥글림의 첫 조각까지 반 칸, 둥글림 안에서는 한 칸씩 꺾인다. 바닥이 두께보다 좁은 컵 · 뭉툭한 다리도 그래서 빼지 않고 적기만 한다
            if (top < 0 && bands.size() > 1 && bands[0].steep && bands[0].lift < 7.0 && bands[1].bend > 1.6 * bands[0].bend && bands[1].bend < 2.6 * bands[0].bend &&
                (bands.size() < 3 || !bands[2].steep || std::max(bands[1].bend, bands[2].bend) < 1.3 * std::min(bands[1].bend, bands[2].bend)))
                for (size_t f : bands[0].faces) doubt[f] = 1;
            if (nearly > top || (main && tall > 3.5 * flat))
                for (size_t i = top + 1; i < bands.size(); ++i)
                    for (size_t f : bands[i].faces)
                        if (bands[i].steep && steep(f)) doubt[f] = 1;
        }
        // 한 띠에서 일부만 벽으로 골랐으면 고르지 않은 메시라 가리지 못한 것이다 — 남은 면을 적는다(벽이 그 10% 도 안 되면 낱장의 흔들림이다)
        std::fill(seen.begin(), seen.end(), 0);
        for (size_t i0 = 0; i0 < N; ++i0) {
            if (!wall[i0] || seen[i0] || faces[i0].side != s) continue;
            std::vector<size_t> ring{i0};
            double out = 0.0, in = 0.0;
            mark[i0] = ++walk;
            for (size_t q = 0; q < ring.size(); ++q) {
                (wall[ring[q]] ? out : in) += k.area[ring[q]];
                if (wall[ring[q]]) seen[ring[q]] = 1;
                for (const auto& [j, len] : k.near[ring[q]])
                    if (mark[j] != walk && faces[j].side == s && steep(j) && turn(ring[q], j) > smooth && std::abs(lift[j] - lift[i0]) <= 4.0) { mark[j] = walk; ring.push_back(j); }
            }
            if (out > 0.1 * in)
                for (size_t i : ring) doubt[i] |= !wall[i];
        }
    }
}

// 기울인 판 · 기둥을 제 축으로 세운다 — 이어진 몸마다 위아래의 가장 넓은 평면 둘이 나란하고 옆벽이 그 축과 나란하면 법선 · 가운데 · 높이를 그 축이 z 인 자리로 돌린다
// (2026-12-28 — 위아래 모서리를 둥글린 기둥 · 상자를 기울이면 한쪽 옆벽이 45° 에 가까워져, 옆벽을 윗면 · 아랫면에 담거나 둥글린 자리를 옆면으로 뺐다)
// still 이 1 인 면의 몸은 그대로 둔다. 돌린 몸은 면마다 그 몸의 번호를, 아니면 0 을 돌려준다
// 그 평면 둘은 몸의 두 끝이고, 그 사이에 같은 쪽을 보는 평평한 자리가 없다 — 꺾은 판의 다리 · 턱이 있는 몸은 세우지 않는다
// (꺾은 판의 가장 넓은 평면이 다리이고 다른 다리가 그것과 78 ~ 102° 로 만나면, 다리의 축으로 세워 다른 다리를 옆벽으로 뺐다)
// 45° 넘게 기운 판이면 그 가장 넓은 평면을 over 에 적는다(모서리를 둥글리면 끝 벽에서 판까지 매끄럽게 이어져, 끝 벽이 섞였는데 말이 없었다)
// never 에는 돌린 몸의 면마다 될 수 없는 쪽을 적는다 — 1 윗면 · 2 아랫면. 그 축으로 잰 높이의 반대쪽 반에 있는 면은 그 쪽이 아니고, 옆벽은 어느 쪽도 아니다(부르는 쪽이 답을 견준다)
inline std::vector<int> standUp(Skin& k, const std::vector<FreeFace>& faces, const std::vector<char>& still, std::vector<Vector3D>& mids, std::vector<double>& rise, std::vector<char>& over,
                                std::vector<char>& never) {
    const double deg = 3.14159265358979323846 / 180.0, within45 = std::cos(44.0 * deg), facing = std::sin(1.0 * deg);
    std::vector<char> done = still, seen(faces.size(), 0);
    std::vector<int> turned(faces.size(), 0);
    auto gather = [&](size_t i0, std::vector<char>& mark, auto&& mine) {
        std::vector<size_t> g{i0};
        mark[i0] = 1;
        for (size_t q = 0; q < g.size(); ++q)
            for (const auto& [j, len] : k.near[g[q]])
                if (!mark[j] && mine(j)) { mark[j] = 1; g.push_back(j); }
        return g;
    };
    for (size_t i0 = 0; i0 < faces.size(); ++i0) {
        if (done[i0] || !(k.area[i0] > 0.0)) continue;
        const std::vector<size_t> body = gather(i0, done, [](size_t) { return true; });
        Vector3D face[2];                             // 윗면 · 아랫면에서 가장 넓은 평면의 법선
        bool plain = true;                            // 그 평면이 45° 안이고 그 쪽 본면의 셋째 몫쯤은 된다 — 더 기운 판이면 끝 벽이 아니라 옆벽이 가장 넓다
        bool leans = true;                            // 그 평면이 45° 밖이고 그 쪽 본면을 모두 더한 것보다 넓다
        for (const int s : {1, -1}) {
            double all = 0.0, most = 0.0;             // 위(아래)에서 본 넓이 — 본면 모두 · 가장 넓은 평면
            for (size_t i : body) {
                if (s * k.n[i].z < facing) continue;
                if (s * k.n[i].z >= within45) all += k.area[i] * s * k.n[i].z;
                if (seen[i]) continue;
                double sum = 0.0;
                Vector3D dir(0, 0, 0);
                for (size_t j : gather(i, seen, [&](size_t j) { return k.n[i].dot(k.n[j]) > std::cos(1.0 * deg); })) { sum += k.area[j] * s * k.n[j].z; dir += k.n[j] * k.area[j]; }
                if (sum > most) { most = sum; face[s < 0] = dir.normalized(); }
            }
            plain = plain && most > 0.3 * all && s * face[s < 0].z >= within45;
            leans = leans && most > 1.2 * all && s * face[s < 0].z < within45;
        }
        if (!(plain || leans) || face[0].dot(face[1]) > -std::cos(2.0 * deg)) continue;
        const Vector3D up = (face[0] - face[1]).normalized(), z(0, 0, 1);
        if (up.z > std::cos(1.0 * deg)) continue;     // 이미 서 있다
        double high = -1e300, low = 1e300, ends = 0.0, amid = 0.0;   // 그 축으로 잰 몸의 두 끝 · 축을 보는 평평한 면의 넓이(두 끝에 놓인 것 · 그 사이에 놓인 것)
        for (size_t i : body)
            if (k.area[i] > 0.0) { high = std::max(high, mids[i].dot(up)); low = std::min(low, mids[i].dot(up)); }
        for (size_t i : body)
            if (const double h = k.n[i].dot(up); std::abs(h) > std::cos(2.0 * deg))
                ((h > 0 ? high - mids[i].dot(up) : mids[i].dot(up) - low) > 0.05 * (high - low) ? amid : ends) += k.area[i];
        if (amid > 0.01 * ends) continue;
        const Vector3D east = up.cross(z).normalized(), north = up.cross(east);
        std::map<long, std::map<int, double>> walls;  // 방위 30° 마다 옆면의 들린 각(°) → 넓이
        auto way = [&](size_t i) { return (std::lround(std::atan2(k.n[i].dot(north), k.n[i].dot(east)) / (30.0 * deg)) + 12) % 12; };
        auto widest = [](const std::map<int, double>& lean) { return std::max_element(lean.begin(), lean.end(), [](const auto& a, const auto& b) { return a.second < b.second; })->first; };
        double all = 0.0;
        for (size_t i : body)
            if (const double h = k.n[i].dot(up); std::abs(h) < within45) {
                walls[way(i)][static_cast<int>(std::lround(std::asin(h) / deg))] += k.area[i];
                all += k.area[i];
            }
        bool prism = all > 0.0;                       // 방위마다 가장 넓은 옆면(45° 넘게 기운 판은 옆면의 평균)이 축과 나란하다 — 지붕 · 비탈진 몸은 어느 쪽이 위인지 이것으로 모른다
        bool skew[2] = {false, false};                // 22° 넘게 들린 면뿐인 방위 — 아래로 · 위로. 둘 다 있으면 모따기를 윗면으로 잘못 잡은 축이다(축에 맞는 모퉁이는 방위마다 같은 꼴이다)
        for (const auto& [at, lean] : walls) {
            double sum = 0.0, rising = 0.0, falling = 0.0, mean = 0.0;   // 옆면 모두 · 그 가운데 위로 · 아래로 기운 것 · 들린 각의 평균
            for (const auto& [h, a] : lean) { sum += a; mean += a * h; (h > 0 ? rising : falling) += h ? a : 0.0; }
            const int most = widest(lean);
            if (std::abs(most) > 22 && lean.at(most) > 0.8 * sum) skew[most > 0] = true;
            if (!(sum > 0.05 * all) || std::abs(leans ? mean / sum : most) <= 12) continue;
            // 옆벽이 12 ~ 22° 벌어졌으면 넓은 쪽 모서리가 각져야 세운다 — 둥글렸으면 세워 놓아도 벽과 둥글림을 가리지 못한다
            if (leans || std::abs(most) > 22 || !((most > 0 ? falling : rising) < 0.01 * sum)) prism = false;
        }
        if (!prism || (skew[0] && skew[1])) continue;
        if (leans) { for (size_t i : body) over[i] = std::abs(k.n[i].dot(up)) > std::cos(2.0 * deg); continue; }
        const double c = up.z, sine = up.cross(z).magnitude();
        auto turn = [&](const Vector3D& v) { return v * c + east.cross(v) * sine + east * (east.dot(v) * (1.0 - c)); };
        for (size_t i : body) {
            const double h = k.n[i].dot(up), level = (mids[i].dot(up) - (high + low) / 2) / (high - low);   // 들린 각의 사인 · 높이(-0.5 ~ 0.5)
            never[i] = level < 0.05 ? 1 : 0;
            if (-level < 0.05) never[i] |= 2;
            if (std::abs(h) < within45)               // 방위마다 가장 넓은 옆면이 옆벽이다. 그것이 22° 넘게 들렸으면 둥글린 모퉁이다
                if (const int most = widest(walls[way(i)]); std::abs(most) <= 22 && std::abs(std::asin(h) / deg - most) < 2.5) never[i] = 3;
            const bool tet = faces[i].type == ElementType::TET4 || faces[i].type == ElementType::TET10;
            const Vector3D out = turn(mids[i] - faces[i].inside);
            turned[i] = static_cast<int>(i0) + 1;
            k.n[i] = turn(k.n[i]);
            mids[i] = turn(mids[i]);
            rise[i] = tet || !(out.magnitude() > 0.0) ? k.n[i].z : out.z / out.magnitude();
        }
    }
    return turned;
}

// 바깥 법선과 이웃 면으로 가른다(2026-12-26 — 예전엔 면 중심이 요소 중심보다 높은지 부호만 봐, 0.001° 기운 판 · 사면체 메시의 옆면이 윗면 · 아랫면으로 나갔다).
//   ① 바깥 법선이 그 축과 45° 안인 면(offset 이 솔리드 원천의 면을 고르는 문턱과 같다)
//   ② 거기서 모서리로 이어져 그 쪽을 보는 면 — 직각(90° ± 15°)으로 꺾인 모서리는 판의 가장자리라 넘지 않는다. 45° 넘게 꺾인 모서리는 요소 중심보다
//      그 쪽에 놓인 면만 넘는다(예전 기준 — 비스듬한 끝벽을 거른다. 사면체는 면 중심의 높이가 모양을 말하지 않아 보지 않는다)
//      그렇게 딸려 온 옆벽은 되돌린다(findWalls — 둥글리거나 모따기한 모서리 아래의 벌어진 벽)
//      ① 의 면이라도 1.2 배 넘게 넓은 윗면과도 아랫면과도 볼록한 직각으로 만나는 무리는 판의 끝 벽이다 — 15° 넘게 기울었으면 옆면으로, 아니면 그 쪽에 두고 rim 을 적는다.
//      (2026-12-28 — 두 배로 보면 두꺼운 휜 판의 끝 벽이 윗면에 남았다. 0.7 배까지 내리면 기울인 상자의 답이 나빠진다) 끝 벽은 통째로 45° 안이다. 가파른 면이 딸린 무리는 아니다 — 각진 마루 너머의 자락일 수 있다(거친 물결 · 꺾은 판)
//   ③ 남은 면 가운데 이어진 무리가 반대쪽 면에 닿지 않는 것 — 도드라진 자리의 가파른 벽이다. 옆면은 윗면과 아랫면을 잇는 벽이다
//   ④ 그 쪽으로 가장 넓은 면이 남았거나 ① 이 한 장도 없으면 파트가 45° 넘게 기운 것이다 — 가르지 않고 그 쪽을 보는 면을 모두 담아 돌려준다(부르는 쪽이 말한다)
// 「그 쪽을 본다」 와 45° 에는 1° 를 비켜 둔다 — 좌표의 반올림으로 답이 갈리지 않게
template <class PosOf>
std::vector<Tilted> classify(std::vector<FreeFace>& faces, const PosOf& pos, std::vector<char> still = {}) {
    const double deg = 3.14159265358979323846 / 180.0;
    const double within45 = std::cos(44.0 * deg), square = std::cos(75.0 * deg), facing = std::sin(1.0 * deg);
    auto corners = [&](size_t i) {               // 겹친 꼭짓점을 걷은 꼭짓점 차례
        std::vector<int> c;
        for (int nid : faces[i].winding)
            if (nid > 0 && std::find(c.begin(), c.end(), nid) == c.end()) c.push_back(nid);
        return c;
    };
    using Edge = std::pair<int, int>;
    Skin skin{std::vector<Vector3D>(faces.size()), std::vector<double>(faces.size(), 0.0), {}};
    skin.near.resize(faces.size());
    std::vector<Vector3D>& n = skin.n;           // 바깥 단위 법선(넓이가 없는 면 · 셸은 0 — 셸은 바깥이 없다)
    std::vector<double>& area = skin.area;
    std::vector<Vector3D> mids(faces.size());    // 면의 가운데
    std::vector<double> rise(faces.size(), 0.0); // 요소 중심에서 면 중심으로 가는 방향의 z(사면체는 법선의 z)
    std::vector<std::pair<Edge, size_t>> edges;  // (모서리, 면) — 정렬해 이웃 면을 찾는다
    for (size_t i = 0; i < faces.size(); ++i) {
        const std::vector<int> c = corners(i);
        if (faces[i].type == ElementType::QUAD4 || c.size() < 3) continue;
        std::vector<Vector3D> p;
        Vector3D mid(0, 0, 0), a(0, 0, 0);
        for (int nid : c) { p.push_back(pos(nid)); mid += p.back(); }
        for (size_t k = 1; k + 1 < p.size(); ++k) a += (p[k] - p[0]).cross(p[k + 1] - p[0]) * 0.5;
        area[i] = a.magnitude();
        if (!(area[i] > 0.0)) continue;
        n[i] = a / area[i];
        mids[i] = mid / static_cast<double>(p.size());
        const Vector3D out = mids[i] - faces[i].inside;
        if (n[i].dot(out) < 0.0) n[i] = -n[i];
        const bool tet = faces[i].type == ElementType::TET4 || faces[i].type == ElementType::TET10;
        rise[i] = tet || !(out.magnitude() > 0.0) ? n[i].z : out.z / out.magnitude();
        for (size_t k = 0; k < c.size(); ++k) edges.push_back({std::minmax(c[k], c[(k + 1) % c.size()]), i});
    }
    std::sort(edges.begin(), edges.end());
    for (size_t a = 0, b = 0; a < edges.size(); a = b) {
        while (b < edges.size() && edges[b].first == edges[a].first) ++b;
        const double length = (pos(edges[a].first.first) - pos(edges[a].first.second)).magnitude();
        for (size_t p = a; p < b; ++p)
            for (size_t q = a; q < b; ++q)
                if (p != q) skin.near[edges[p].second].push_back({edges[q].second, length});
    }
    still.resize(faces.size(), 0);
    const std::vector<Vector3D> given = n;       // 돌리기 전의 법선
    std::vector<char> over(faces.size(), 0), never(faces.size(), 0);
    const std::vector<int> turned = standUp(skin, faces, still, mids, rise, over, never);
    auto eachNeighbor = [&](size_t i, auto&& fn) { for (const auto& [j, length] : skin.near[i]) fn(j); };
    auto raised = [&](size_t i, int s) { return s * n[i].z >= facing && s * rise[i] >= facing; };
    std::map<std::pair<int, int>, size_t> firsts;   // (PID, 쪽) → ① 의 면 수
    std::vector<int> core(faces.size(), -1);        // 면이 딸린 본면 — ① 의 면이 매끄럽게 이어진 무리
    std::vector<double> wide;                       // 본면의 위(아래)에서 본 넓이
    for (size_t i0 = 0; i0 < faces.size(); ++i0) {
        const int s = n[i0].z >= within45 ? 1 : -n[i0].z >= within45 ? -1 : 0;
        if (s == 0 || core[i0] >= 0) continue;
        const int id = static_cast<int>(wide.size());
        wide.push_back(0.0);
        std::vector<size_t> group{i0};
        core[i0] = id;
        for (size_t k = 0; k < group.size(); ++k) {
            const size_t i = group[k];
            faces[i].side = s;
            ++firsts[{faces[i].pid, s}];
            wide[id] += area[i] * std::abs(n[i].z);
            eachNeighbor(i, [&](size_t j) {
                if (core[j] < 0 && s * n[j].z >= within45 && n[i].dot(n[j]) > within45) { core[j] = id; group.push_back(j); }
            });
        }
    }
    for (const int s : {1, -1}) {
        std::vector<size_t> todo;                   // 넓은 본면부터 넓힌다 — 면은 먼저 닿은 본면에 딸린다
        for (size_t i = 0; i < faces.size(); ++i)
            if (faces[i].side == s) todo.push_back(i);
        std::stable_sort(todo.begin(), todo.end(), [&](size_t a, size_t b) { return wide[core[a]] < wide[core[b]]; });
        while (!todo.empty()) {
            const size_t i = todo.back();
            todo.pop_back();
            eachNeighbor(i, [&](size_t j) {
                const double turn = n[i].dot(n[j]);
                if (faces[j].side != 0 || s * n[j].z < facing || !(turn > within45 || (std::abs(turn) > square && raised(j, s)))) return;
                faces[j].side = s;
                core[j] = core[i];
                todo.push_back(j);
            });
        }
    }
    std::vector<char> wall(faces.size(), 0), doubt(faces.size(), 0);   // wall — 1 벌어진 옆벽 · 2 판의 끝 벽
    std::vector<double> flat, sheet;                // 본면의 넓이 · 거기에 딸린 면까지의 넓이
    auto measure = [&]() {
        flat.assign(wide.size(), 0.0);
        sheet.assign(wide.size(), 0.0);
        for (size_t i = 0; i < faces.size(); ++i)
            if (faces[i].side != 0) {
                sheet[core[i]] += area[i];
                if (std::abs(n[i].z) >= within45) flat[core[i]] += area[i];
            }
    };
    // 면 i 가 ratio 배 넘게 넓은 본면의 면 j 와 볼록한 직각으로 만난다
    auto meets = [&](size_t i, size_t j, double ratio) {
        return faces[j].side != 0 && sheet[core[j]] > ratio * sheet[core[i]] && std::abs(n[i].dot(n[j])) <= square && n[i].dot(mids[j] - mids[i]) < 0.0;
    };
    measure();
    // 꺾은 판 다리의 끝 — 두 배 넘게 넓은 윗면과 아랫면이 서로 나란하고(판의 두 면), 끝은 그 둘과 맞댄 변이 마주 보는 띠다. 넓이가 맞댄 길이의 평균 x 둘레의 나머지 반과 5% 안에서
    // 같거나, 남는 둘레가 없다(컵의 테)
    // (만나기만 하면 끝으로 보았더니 모서리를 거칠게 둥글린 각뿔대 · 기울인 덩어리의 벽도 끝이 되어, 벌어진 옆벽이 말없이 윗면 · 아랫면에 남았다)
    struct End { double round = 0.0, length[2] = {0.0, 0.0}; std::set<std::array<long, 3>> beside[2]; };   // 둘레 · 같은 쪽(반대쪽)과 만난 길이와 거기 닿은 면의 법선(만 배)
    std::vector<End> ends(wide.size());
    for (size_t i = 0; i < faces.size(); ++i)
        if (faces[i].side != 0)
            for (const auto& [j, length] : skin.near[i]) {
                End& e = ends[core[i]];
                if (core[j] != core[i]) e.round += length;
                if (!meets(i, j, 2.0)) continue;
                const bool far = faces[j].side != faces[i].side;
                e.length[far] += length;
                e.beside[far].insert({std::lround(n[j].x * 10000), std::lround(n[j].y * 10000), std::lround(n[j].z * 10000)});
            }
    std::vector<char> legs(wide.size(), 0);
    for (size_t c = 0; c < wide.size(); ++c)
        if (const double along = (ends[c].length[0] + ends[c].length[1]) / 2, rest = ends[c].round / 2 - along;
            std::min(ends[c].length[0], ends[c].length[1]) > 0.0 && (rest < 0.01 * along || std::abs(flat[c] - along * rest) < 0.05 * flat[c]))
            for (const auto& a : ends[c].beside[0])
                for (const auto& b : ends[c].beside[1])
                    if (!legs[c] && a[0] * b[0] + a[1] * b[1] + a[2] * b[2] < -1e8 * std::cos(2.0 * deg)) legs[c] = 1;
    findWalls(skin, faces, core, wide, legs, mids, wall, doubt);
    for (size_t i = 0; i < faces.size(); ++i)
        if (wall[i]) faces[i].side = 0;
    // 판의 끝 벽(2026-12-26 — 한쪽 끝이 45° 넘게 기운 호의 끝 벽이 윗면에 들어, 그 면에 편 메시가 끝을 넘어갔다)
    measure();
    std::vector<char> joins(wide.size(), 0);        // 볼록한 직각으로 만나는, 1.2 배 넘게 넓은 본면 — 1 같은 쪽 · 2 반대쪽. 3 이면 판의 끝 벽이다
    for (size_t i = 0; i < faces.size(); ++i)
        if (faces[i].side != 0)
            eachNeighbor(i, [&](size_t j) { if (meets(i, j, 1.2)) joins[core[i]] |= faces[j].side == faces[i].side ? 1 : 2; });
    for (size_t i = 0; i < faces.size(); ++i)
        if (faces[i].side != 0 && joins[core[i]] == 3 && sheet[core[i]] < 1.05 * flat[core[i]]) {
            if (wide[core[i]] >= flat[core[i]] * std::cos(14.0 * deg)) faces[i].rim = !turned[i] || std::abs(given[i].z) >= std::cos(15.0 * deg);   // 글의 각도는 z 축에서 잰 것이다
            else { wall[i] = 2; faces[i].side = 0; }
        }
    std::vector<char> seen(faces.size(), 0);
    std::vector<std::pair<size_t, int>> more;       // ③ 이 담을 (면, 쪽) — 무리를 다 가른 뒤에 적는다
    for (size_t i0 = 0; i0 < faces.size(); ++i0) {
        if (faces[i0].side != 0 || seen[i0] || !(area[i0] > 0.0)) continue;
        std::vector<size_t> group{i0};
        seen[i0] = 1;
        bool up = false, down = false;              // 무리가 닿은 쪽
        for (size_t k = 0; k < group.size(); ++k)
            eachNeighbor(group[k], [&](size_t j) {
                if (faces[j].side > 0) up = true;
                else if (faces[j].side < 0) down = true;
                else if (!seen[j] && n[group[k]].dot(n[j]) > within45) { seen[j] = 1; group.push_back(j); }
            });
        for (size_t i : group) {
            if (wall[i]) continue;
            if (!down && n[i].z >= facing) more.push_back({i, 1});
            if (!up && -n[i].z >= facing) more.push_back({i, -1});
        }
    }
    for (const auto& [i, s] : more) faces[i].side = s;
    // 돌려서 가른 답이 ① 의 면(z 축과 45° 안)을 그 쪽에서 빼거나 될 수 없는 쪽에 담거나 세워 놓고도 ④ 로 끝나면 기울인 판이 아니다 — 그 몸은 돌리지 않고 다시 가른다
    std::vector<char> lost(faces.size() + 1, 0);
    for (size_t i = 0; i < faces.size(); ++i)
        if (turned[i] && ((std::abs(given[i].z) >= within45 && faces[i].side * given[i].z <= 0.0) || (faces[i].side != 0 && (never[i] & (faces[i].side > 0 ? 1 : 2))))) lost[turned[i]] = lost[0] = 1;
    std::vector<Tilted> out;
    for (const int s : {1, -1}) {
        struct Seen { double taken = 0.0, left = 0.0, doubt = 0.0; bool over = false; };   // 위(아래)에서 본 넓이 — doubt 는 옆에서 본 넓이
        std::map<int, Seen> byPid;
        for (size_t i = 0; i < faces.size(); ++i) {
            doubt[i] = doubt[i] && std::abs(given[i].z) < within45;
            if (over[i] && raised(i, s) && (faces[i].side == s || wall[i] == 1)) byPid[faces[i].pid].over = true;
            if (faces[i].side == s) {
                byPid[faces[i].pid].taken += area[i] * std::abs(n[i].z);
                if (doubt[i]) byPid[faces[i].pid].doubt += area[i] * std::hypot(n[i].x, n[i].y);
            } else if (raised(i, s) && wall[i] != 1)   // 끝 벽은 그 쪽을 보는 면이라 담은 것으로 센다 — 뺐다고 파트가 기운 것은 아니다
                (wall[i] ? byPid[faces[i].pid].taken : byPid[faces[i].pid].left) += area[i] * std::abs(n[i].z);
        }
        for (const auto& [pid, seenArea] : byPid) {
            Tilted t{pid, s, 0, 0, seenArea.left <= seenArea.taken && firsts.count({pid, s}) > 0};
            if (t.unsure && !seenArea.over && !(seenArea.doubt > 0.01 * seenArea.taken)) continue;
            for (size_t i = 0; i < faces.size(); ++i) {
                if (!t.unsure && turned[i] && faces[i].pid == pid) lost[turned[i]] = lost[0] = 1;
                if (t.unsure) {
                    if (faces[i].pid == pid && faces[i].side == s) { ++t.all; t.steep += doubt[i] || (seenArea.over && std::abs(given[i].z) < within45); }
                    continue;
                }
                if (faces[i].pid != pid || !(faces[i].side == s || raised(i, s))) continue;
                faces[i].side = s;
                ++t.all;
                t.steep += s * n[i].z < within45;
            }
            if (t.steep || !t.unsure) out.push_back(t);
        }
    }
    if (lost[0]) {
        for (size_t i = 0; i < faces.size(); ++i) { still[i] |= lost[turned[i]] && turned[i]; faces[i].side = 0; faces[i].rim = false; }
        return classify(faces, pos, still);
    }
    return out;
}

inline std::string tiltedText(const Tilted& t) {
    const std::string face = t.side > 0 ? "윗면" : "아랫면";
    if (t.unsure)
        return "PID " + std::to_string(t.pid) + " 의 " + face + " " + std::to_string(t.all) + " 장 가운데 " + std::to_string(t.steep) + " 장은 z 축에서 45° 넘게 기울었는데 " +
               "기운 판인지 벌어진 옆벽 · 둥글린 모서리인지 가리지 못해 " + face + "에 두었다. 산출에서 그 자리를 확인하십시오";
    return "PID " + std::to_string(t.pid) + " 은 z 축에서 45° 넘게 기운 파트라 " + face + "과 옆면을 가르지 못한다 — " +
           (t.side > 0 ? "위" : "아래") + "를 보는 면 " + std::to_string(t.all) + " 장을 모두 " + face + "으로 보았다(그 가운데 " +
           std::to_string(t.steep) + " 장이 45° 넘게 기울었다). 옆면을 빼려면 그 면이 z 축을 보게 세운 덱에서 뽑으십시오";
}

// 「자유면 28 장 — 윗면 8 · 아랫면 8 · 옆면 12」
inline std::string countText(const std::vector<FreeFace>& faces) {
    size_t up = 0, down = 0, rim = 0;
    for (const auto& f : faces) { up += f.side > 0; down += f.side < 0; rim += f.rim; }
    return "자유면 " + std::to_string(faces.size()) + " 장 — 윗면 " + std::to_string(up) + " · 아랫면 " + std::to_string(down) + " · 옆면 " +
           std::to_string(faces.size() - up - down) +
           (rim ? "(윗면 · 아랫면 가운데 " + std::to_string(rim) + " 장은 판의 끝 벽인데 z 축에서 15° 안이라 그 쪽에 두었다)" : "");
}

// 위 · 아래 면이 하나도 없을 때 덧붙일 까닭 — 대상이 셸뿐이다(솔리드가 있으면 빈 글). way 는 그 자리의 다른 길
inline std::string shellOnlyText(const std::vector<FreeFace>& faces, const std::string& way = "") {
    if (faces.empty() || std::any_of(faces.begin(), faces.end(), [](const FreeFace& f) { return f.type != ElementType::QUAD4; })) return std::string();
    return " — 솔리드가 없다(셸 " + std::to_string(faces.size()) + " 장). 윗면 · 아랫면은 솔리드의 자유면에서 고른다" + (way.empty() ? "" : ". " + way);
}

}  // namespace surfacesides
}  // namespace KooRemapper
