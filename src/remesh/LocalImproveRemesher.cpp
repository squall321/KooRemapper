#include "remesh/LocalImproveRemesher.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <sstream>
#include <unordered_map>
#include <unordered_set>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/remesh]]

// =============================================================================
// ★2026-12-04 다시 지음(사용자 결정 「localimprove 고친다」 · δ7b). 이 전 판은 망가진 메시를 rc 0 으로 냈다 — 안쪽만 흔든 Kuhn 6³ 상자
//   (사면체 1296 · 부피 216)를 face 고리로 돌리면 사면체 32597 · 부피 275.16 · 셋 넘는 사면체가 나눠 쓴 면 3033 · 최소 척도 야코비안 ≈0.
//   까닭 셋(실측 — 아래 연산마다 적었다).
//   ① 2-3 뒤집기의 「맞나」 검사가 비어 있었다 — 새 사면체 셋을 하나씩 「부피가 음이면 두 절점을 바꿔」 양으로 만든 뒤 양인지 봤다.
//      그래서 두 사면체가 이룬 쌍뿔이 볼록하지 않아 셋이 서로 겹치는 뒤집기도 받았다 — 부피가 늘고(겹친 자리를 두 번 센다) 한 면을 셋 넘는
//      사면체가 나눠 쓰고 패치 겉면이 덮였다(나눔 없이도 216 → 222.27 · 그런 면 16).
//   ② 나눔(중심점 넣기)은 쓸수록 나빠진다 — 중심점이 사면체를 부피 1/4 짜리 넷으로 가르고 넷 가운데 둘은 부모의 가장 긴 모서리를 그대로
//      가진다. 그 둘의 척도 야코비안은 부모의 1/4 이다(정사면체도 0.25). 목표 밑 사면체를 바깥 반복마다 나눠 수가 네 배씩 늘고 최소값은
//      네 배씩 줄었다(1296 → 32597 · ≈0).
//   ③ 매끄럽게 하기는 옮긴 뒤 이웃 사면체가 하나라도 뒤집혀 있으면 받지 않았다(「뒤집힌 것이 없어야 받는다」) — 한 번에 다 풀리지 않는
//      엉킴을 풀 수 없었고, 반대로 뒤집히지만 않으면 품질이 떨어지는 이동도 받았다.
//   이제 모든 연산은 같은 받기 규칙을 따른다 — 그 연산이 건드리는 사면체들의 **최소 척도 야코비안이 오를 때만** 받는다. 위상을 바꾸는 연산
//   (뒤집기 · 나눔)은 덱의 방향(절점 차례)을 이어받아 새 사면체를 짓고 **모두 양의 부피**일 때만 받는다 — 그러면 부호 부피 합이 그대로이고
//   겹침이 없다. 패치 겉면(경계 삼각형)은 어떤 연산도 바꾸지 않는다(겉면 절점은 그대로 · 뒤집기 · 나눔은 패치 안쪽 면 · 모서리에서만).
//   이웃과 방향이 맞물리지 않는 사면체(절점 차례가 뒤집힌 덱)와 그 절점은 건드리지 않는다 · 패치 밖 요소가 이미 쓰는 모서리는 다시 짓지
//   않는다(엉킨 덱에서 같은 사면체가 둘 생겼다).
// =============================================================================

namespace KooRemapper {
namespace remesh {

namespace {

constexpr double EQ_NORM = 0.11785113019775793;  // sqrt(2)/12 — 정사면체의 V / Lmax^3
constexpr double GAIN = 1e-9;                     // 받기 규칙의 「오른다」 문턱(척도 야코비안)
constexpr double POSITIVE = 1e-12;                // 새 사면체의 「양의 부피」 문턱(척도 야코비안)

// LS-DYNA TET4 face convention (PatchExtractor 와 같다) — face f is opposite vertex f, wound so its normal points away from it
// when the tet has positive volume.
constexpr int LOCAL_FACE[4][3] = {
    {1, 2, 3}, {0, 3, 2}, {0, 1, 3}, {0, 2, 1}
};
constexpr int LOCAL_EDGE[6][2] = {
    {0, 1}, {0, 2}, {0, 3}, {1, 2}, {1, 3}, {2, 3}
};

double tetSignedVolume(const Vector3D& p0, const Vector3D& p1,
                       const Vector3D& p2, const Vector3D& p3) {
    return (p1 - p0).dot((p2 - p0).cross(p3 - p0)) / 6.0;
}

// Scaled Jacobian as used by PatchExtractor / the orchestrator: V / Lmax^3 normalised so the regular tet is 1.0,
// 0 = degenerate, < 0 = inverted.
double tetMinJac(const Vector3D& p0, const Vector3D& p1,
                 const Vector3D& p2, const Vector3D& p3) {
    const double V = tetSignedVolume(p0, p1, p2, p3);
    const double maxEdge = std::max({(p1 - p0).magnitude(), (p2 - p0).magnitude(), (p3 - p0).magnitude(),
                                     (p2 - p1).magnitude(), (p3 - p1).magnitude(), (p3 - p2).magnitude()});
    if (maxEdge < 1e-12) return 0.0;
    return (V / (maxEdge * maxEdge * maxEdge)) / EQ_NORM;
}

// Project a 3D vector onto the plane defined by unit normal n.
Vector3D projectToPlane(const Vector3D& v, const Vector3D& n) {
    const double d = v.dot(n);
    return Vector3D(v.x - d * n.x, v.y - d * n.y, v.z - d * n.z);
}

// Apply node.moveTolerance constraint relative to original position.
Vector3D clampToTolerance(const Vector3D& proposed, const Vector3D& original, double tol) {
    if (tol <= 0.0) return proposed;
    const Vector3D delta = proposed - original;
    const double mag = delta.magnitude();
    if (mag <= tol) return proposed;
    return original + delta * (tol / mag);
}

// Hash key for an unordered face triple.
struct FaceKey3 {
    int a, b, c;  // sorted ascending
    bool operator==(const FaceKey3& o) const { return a == o.a && b == o.b && c == o.c; }
};
struct FaceKey3Hash {
    size_t operator()(const FaceKey3& f) const noexcept {
        size_t h = std::hash<int>{}(f.a);
        h ^= std::hash<int>{}(f.b) + 0x9e3779b9 + (h << 6) + (h >> 2);
        h ^= std::hash<int>{}(f.c) + 0x9e3779b9 + (h << 6) + (h >> 2);
        return h;
    }
};
FaceKey3 sortedKey3(int a, int b, int c) {
    int v[3] = {a, b, c};
    std::sort(v, v + 3);
    return {v[0], v[1], v[2]};
}

// (v0,v1,v2,v3) 가 t 의 절점 차례를 짝 치환으로 옮긴 것인가 — 덱이 정한 방향(같은 부호 부피)을 이어받는지 본다. 네 절점이 t 의 것이 아니면 false
bool sameOrientation(const PatchTet& t, int v0, int v1, int v2, int v3) {
    const int want[4] = {v0, v1, v2, v3};
    int perm[4];
    for (int i = 0; i < 4; ++i) {
        perm[i] = -1;
        for (int k = 0; k < 4; ++k)
            if (t.n[k] == want[i]) perm[i] = k;
        if (perm[i] < 0) return false;
    }
    int inversions = 0;
    for (int i = 0; i < 4; ++i)
        for (int k = i + 1; k < 4; ++k)
            if (perm[i] > perm[k]) ++inversions;
    return inversions % 2 == 0;
}

// 패치 안의 사면체 무리 — 연산이 죽인 사면체는 표지로 남기고(alive) 면 표 · 절점 표를 그 자리에서 고친다. 겉면(한 번만 쓰인 면)은 연산이
// 건드리지 않으니 처음 표가 그대로 맞다.
class TetSoup {
public:
    TetSoup(std::vector<PatchNode>& nodes, const std::vector<PatchTet>& tets,
            const std::vector<std::pair<int, int>>& outsideEdges) : nodes_(nodes) {
        nodeTets_.resize(nodes_.size());
        for (const auto& t : tets) add(t);
        for (const auto& [a, b] : outsideEdges) outside_.insert(edgeKey(a, b));
        // 방향이 맞물리지 않는 사면체 — 이웃과 나눠 쓰는 면을 같은 감김으로 쓴다(한쪽 절점 차례가 뒤집혔다). T1 ≅ (b,a,c,d1) 이면(면 f 를
        // 바깥 감김 (a,b,c) 로 읽은 꼴) 맞물린 이웃은 (a,b,c,d2) 다. 어긋난 쌍은 둘 다 표시하고 어떤 연산도 그 사면체 · 그 절점을 건드리지
        // 않는다 — 부호 부피가 그대로라는 셈(뒤집기 · 절점 옮기기)은 방향이 맞물린 덱에서만 선다
        for (int t1 = 0; t1 < size(); ++t1) {
            const PatchTet& T1 = tets_[t1];
            for (int f = 0; f < 4; ++f) {
                const int a = T1.n[LOCAL_FACE[f][0]], b = T1.n[LOCAL_FACE[f][1]], c = T1.n[LOCAL_FACE[f][2]];
                const auto* users = faceTets(a, b, c);
                if (!users || users->size() != 2) continue;
                const int t2 = (*users)[0] == t1 ? (*users)[1] : (*users)[0];
                int d2 = -1;
                for (int v : tets_[t2].n)
                    if (v != a && v != b && v != c) d2 = v;
                if (d2 < 0 || !sameOrientation(tets_[t2], a, b, c, d2)) odd_[t1] = odd_[t2] = 1;
            }
        }
    }

    // 방향이 맞물리지 않는 사면체인가(위)
    bool odd(int i) const { return odd_[i] != 0; }
    bool anyOdd(const std::vector<int>& ids) const {
        for (int i : ids)
            if (odd_[i]) return true;
        return false;
    }

    // 패치 밖 요소가 이미 쓰는 모서리인가(RemeshTask::outsideEdges)
    bool outsideEdge(int a, int b) const { return outside_.count(edgeKey(a, b)) > 0; }

    std::vector<PatchNode>& nodes() { return nodes_; }
    int size() const { return (int)tets_.size(); }
    bool alive(int i) const { return alive_[i] != 0; }
    const PatchTet& tet(int i) const { return tets_[i]; }

    double quality(const PatchTet& t) const {
        return tetMinJac(nodes_[t.n[0]].position, nodes_[t.n[1]].position, nodes_[t.n[2]].position, nodes_[t.n[3]].position);
    }
    double quality(int i) const { return quality(tets_[i]); }

    int add(const PatchTet& t) {
        const int idx = (int)tets_.size();
        tets_.push_back(t);
        alive_.push_back(1);
        odd_.push_back(0);
        for (const auto& f : LOCAL_FACE) faces_[sortedKey3(t.n[f[0]], t.n[f[1]], t.n[f[2]])].push_back(idx);
        for (int v : t.n) {
            if ((size_t)v >= nodeTets_.size()) nodeTets_.resize((size_t)v + 1);
            nodeTets_[v].push_back(idx);
        }
        return idx;
    }

    void kill(int idx) {
        alive_[idx] = 0;
        const PatchTet& t = tets_[idx];
        for (const auto& f : LOCAL_FACE) {
            auto it = faces_.find(sortedKey3(t.n[f[0]], t.n[f[1]], t.n[f[2]]));
            if (it == faces_.end()) continue;
            auto& v = it->second;
            v.erase(std::remove(v.begin(), v.end(), idx), v.end());
            if (v.empty()) faces_.erase(it);
        }
        // nodeTets_ 는 게으르게 — 쓰는 쪽이 alive 를 본다
    }

    // 죽인 사면체를 제 번호로 되살린다(나눔을 되돌릴 때) — 절점 표에는 아직 남아 있다
    void revive(int idx) {
        alive_[idx] = 1;
        const PatchTet& t = tets_[idx];
        for (const auto& f : LOCAL_FACE) faces_[sortedKey3(t.n[f[0]], t.n[f[1]], t.n[f[2]])].push_back(idx);
    }

    // 면을 쓰는 산 사면체 수(0 이면 없는 면)
    int faceUse(int a, int b, int c) const {
        auto it = faces_.find(sortedKey3(a, b, c));
        return it == faces_.end() ? 0 : (int)it->second.size();
    }
    const std::vector<int>* faceTets(int a, int b, int c) const {
        auto it = faces_.find(sortedKey3(a, b, c));
        return it == faces_.end() ? nullptr : &it->second;
    }

    // 절점을 쓰는 산 사면체
    std::vector<int> around(int v) const {
        std::vector<int> out;
        if ((size_t)v >= nodeTets_.size()) return out;
        for (int i : nodeTets_[v])
            if (alive_[i] && std::find(out.begin(), out.end(), i) == out.end()) out.push_back(i);
        return out;
    }

    // 모서리 (p, q) 를 두른 산 사면체
    std::vector<int> shell(int p, int q) const {
        std::vector<int> out;
        for (int i : around(p)) {
            const auto& n = tets_[i].n;
            if (n[0] == q || n[1] == q || n[2] == q || n[3] == q) out.push_back(i);
        }
        return out;
    }

    // 모서리가 패치 안쪽인가 — 그 모서리를 가진 면이 모두 두 사면체에 쓰인다(겉면 · 겉면에 닿은 모서리가 아니다 · 둘레가 닫혔다)
    bool interiorEdge(int p, int q, const std::vector<int>& sh) const {
        if (sh.size() < 3) return false;
        for (int i : sh) {
            for (int v : tets_[i].n) {
                if (v == p || v == q) continue;
                if (faceUse(p, q, v) != 2) return false;
            }
        }
        return true;
    }

    double minQuality(const std::vector<int>& ids) const {
        double m = std::numeric_limits<double>::max();
        for (int i : ids) m = std::min(m, quality(i));
        return m;
    }

    std::vector<PatchTet> aliveTets() const {
        std::vector<PatchTet> out;
        out.reserve(tets_.size());
        for (size_t i = 0; i < tets_.size(); ++i)
            if (alive_[i]) out.push_back(tets_[i]);
        return out;
    }

private:
    static long long edgeKey(int a, int b) {
        return ((long long)std::min(a, b) << 32) | (unsigned int)std::max(a, b);
    }
    std::unordered_set<long long> outside_;
    std::vector<PatchNode>& nodes_;
    std::vector<PatchTet> tets_;
    std::vector<char> alive_;
    std::vector<char> odd_;
    std::unordered_map<FaceKey3, std::vector<int>, FaceKey3Hash> faces_;
    std::vector<std::vector<int>> nodeTets_;
};

// 한 절점을 그 절점을 쓰는 사면체들의 중심의 중심 쪽으로 옮겨 본다 — 최소 척도 야코비안이 오를 때만 받는다(한 걸음 · 반 · 1/4).
//   겉면의 자유 절점(surface_move_tolerance > 0)은 접평면 안에서 · 처음 자리에서 그 거리 안에서만. 방향이 맞물리지 않는 사면체의 절점은
//   옮기지 않는다(그 둘레에서는 옮기면 부호 부피 합이 바뀐다).
// ★예전엔 「옮긴 뒤 이웃 사면체가 모두 양의 부피면 받는다」 였다 — 한 번에 다 풀리지 않는 엉킴(뒤집힌 이웃이 남는 이동)은 받지 않아 풀 수
//   없었고, 뒤집히지만 않으면 품질이 떨어지는 이동도 받았다(③).
bool smoothNode(TetSoup& soup, int ni, const Vector3D& original) {
    PatchNode& pn = soup.nodes()[ni];
    if (pn.isFixed) return false;
    const std::vector<int> inc = soup.around(ni);
    if (inc.empty() || soup.anyOdd(inc)) return false;
    const double before = soup.minQuality(inc);

    Vector3D target(0, 0, 0);
    for (int ti : inc) {
        const auto& t = soup.tet(ti);
        const auto& N = soup.nodes();
        target += (N[t.n[0]].position + N[t.n[1]].position + N[t.n[2]].position + N[t.n[3]].position) * 0.25;
    }
    target = target * (1.0 / (double)inc.size());

    const Vector3D start = pn.position;
    for (double lam : {1.0, 0.5, 0.25}) {
        Vector3D cand = start + (target - start) * lam;
        if (pn.tangentNormal.magnitude() > 1e-9) cand = original + projectToPlane(cand - original, pn.tangentNormal);
        cand = clampToTolerance(cand, original, pn.moveTolerance > 0 ? pn.moveTolerance : 1e30);
        pn.position = cand;
        if (soup.minQuality(inc) > before + GAIN) return true;
    }
    pn.position = start;
    return false;
}

int smoothPass(TetSoup& soup, const std::vector<Vector3D>& original) {
    int moved = 0;
    for (size_t ni = 0; ni < soup.nodes().size(); ++ni)
        if (smoothNode(soup, (int)ni, original[ni])) ++moved;
    return moved;
}

// -----------------------------------------------------------------------
// 2-3 뒤집기 — 면 (a,b,c) 를 나눠 쓰는 두 사면체 T1 · T2 를, 두 꼭짓점 d1 · d2 를 잇는 새 모서리를 두른 셋으로 바꾼다.
//   덱의 방향을 이어받는다: T1 의 면 f 를 그 차례대로 (a,b,c) 라 하면(바깥쪽 감김) T1 ≅ (b,a,c,d1) · 맞물린 T2 ≅ (a,b,c,d2) 이고 새 셋은
//   (b,a,d2,d1) · (a,c,d2,d1) · (c,b,d2,d1) 이다 — 부호 부피 합이 T1 + T2 그대로. 셋 다 양의 부피면 쌍뿔이 볼록하다(d1 d2 가 삼각형
//   안을 지난다). T1 이 뒤집혀 있어도 셋이 다 양이면 받는다(엉킨 자리를 푼다 — 셋이 덮는 자리 = 부호 합의 자리).
// ★예전엔 셋을 하나씩 「음이면 두 절점을 바꿔」 양으로 만든 뒤 양인지 봤다 — 볼록하지 않은 쌍뿔에서 서로 겹치는 셋을 받았다(①).
// -----------------------------------------------------------------------
int flip23Pass(TetSoup& soup, double target) {
    int flips = 0;
    const int n0 = soup.size();
    for (int t1 = 0; t1 < n0; ++t1) {
        for (int f = 0; f < 4 && soup.alive(t1); ++f) {
            const PatchTet T1 = soup.tet(t1);
            const int a = T1.n[LOCAL_FACE[f][0]], b = T1.n[LOCAL_FACE[f][1]], c = T1.n[LOCAL_FACE[f][2]];
            const int d1 = T1.n[f];
            const auto* users = soup.faceTets(a, b, c);
            if (!users || users->size() != 2) continue;   // 겉면(한 번) · 망가진 면
            const int t2 = (*users)[0] == t1 ? (*users)[1] : (*users)[0];
            const PatchTet T2 = soup.tet(t2);
            int d2 = -1;
            for (int v : T2.n)
                if (v != a && v != b && v != c) d2 = v;
            if (d2 < 0 || d2 == d1) continue;
            if (soup.odd(t1) || soup.odd(t2)) continue;   // 방향이 맞물리지 않는다 — 건드리지 않는다(맞물렸으면 T2 ≅ (a,b,c,d2))
            const double oldMin = std::min(soup.quality(t1), soup.quality(t2));
            if (oldMin >= target) continue;
            // 새 모서리 d1 d2 가 이미 있으면(엉킨 덱 — 패치 안 · 밖 다른 데서 이미 이어졌다) 같은 면 · 같은 사면체가 생긴다
            if (!soup.shell(d1, d2).empty() || soup.outsideEdge(d1, d2)) continue;
            const PatchTet C[3] = {{{b, a, d2, d1}}, {{a, c, d2, d1}}, {{c, b, d2, d1}}};
            double newMin = std::numeric_limits<double>::max();
            for (const auto& ct : C) newMin = std::min(newMin, soup.quality(ct));
            if (newMin <= POSITIVE || newMin <= oldMin + GAIN) continue;
            soup.kill(t1);
            soup.kill(t2);
            for (const auto& ct : C) soup.add(ct);
            ++flips;
        }
    }
    return flips;
}

// -----------------------------------------------------------------------
// 3-2 뒤집기(모서리 없애기) — 패치 안쪽 모서리 (p,q) 를 꼭 세 사면체가 두르면 그 모서리를 없애고 둘로 바꾼다. 2-3 의 거꾸로다 —
//   세 사면체를 덱의 방향대로 (x,y,p,q) 로 적으면 x → y 가 둘레를 한 바퀴 도는 (a → b → c → a) 이고 새 둘은 (a,b,c,q) · (b,a,c,p) 다.
//   둘 다 양의 부피 · 최소 척도 야코비안이 오를 때만 받는다. 얇은 사면체(sliver)를 없애는 연산이다.
// -----------------------------------------------------------------------
int flip32Pass(TetSoup& soup, double target) {
    int flips = 0;
    const int n0 = soup.size();
    for (int t = 0; t < n0; ++t) {
        for (int e = 0; e < 6 && soup.alive(t); ++e) {
            const PatchTet T = soup.tet(t);
            const int p = T.n[LOCAL_EDGE[e][0]], q = T.n[LOCAL_EDGE[e][1]];
            const std::vector<int> sh = soup.shell(p, q);
            if (sh.size() != 3) continue;
            if (*std::min_element(sh.begin(), sh.end()) != t) continue;   // 모서리마다 한 번
            if (!soup.interiorEdge(p, q, sh) || soup.anyOdd(sh)) continue;
            const double oldMin = soup.minQuality(sh);
            if (oldMin >= target) continue;
            // 둘레 — 사면체마다 (x,y,p,q) 가 덱의 방향인 x → y
            std::array<std::pair<int, int>, 3> step{};
            bool ok = true;
            for (int k = 0; k < 3 && ok; ++k) {
                int o[2], m = 0;
                for (int v : soup.tet(sh[k]).n)
                    if (v != p && v != q && m < 2) o[m++] = v;
                if (m != 2) { ok = false; break; }
                if (sameOrientation(soup.tet(sh[k]), o[0], o[1], p, q)) step[k] = {o[0], o[1]};
                else if (sameOrientation(soup.tet(sh[k]), o[1], o[0], p, q)) step[k] = {o[1], o[0]};
                else ok = false;
            }
            if (!ok) continue;
            const int a = step[0].first, b = step[0].second;
            int c = -1;
            for (const auto& s : step)
                if (s.first == b) c = s.second;
            bool cycle = c >= 0 && c != a && c != b;
            if (cycle) {
                bool closes = false;
                for (const auto& s : step)
                    if (s.first == c && s.second == a) closes = true;
                cycle = closes;
            }
            if (!cycle) continue;   // 방향이 맞물리지 않는 둘레 — 건드리지 않는다
            if (soup.faceUse(a, b, c)) continue;   // 새 면이 이미 있다(엉킨 덱)
            // 세 모서리를 다 패치 밖 요소도 쓴다 — 밖에 같은 면이 있을 수 있다(엉킨 덱)
            if (soup.outsideEdge(a, b) && soup.outsideEdge(b, c) && soup.outsideEdge(c, a)) continue;
            const PatchTet N1{{a, b, c, q}}, N2{{b, a, c, p}};
            const double newMin = std::min(soup.quality(N1), soup.quality(N2));
            if (newMin <= POSITIVE || newMin <= oldMin + GAIN) continue;
            for (int i : sh) soup.kill(i);
            soup.add(N1);
            soup.add(N2);
            ++flips;
        }
    }
    return flips;
}

// -----------------------------------------------------------------------
// 나눔 — 목표 밑 사면체의 패치 안쪽 모서리(긴 것부터)를 가운데 점으로 가른다. 그 모서리를 두른 사면체마다 둘로(p 쪽 · q 쪽 — 덱의 방향 그대로),
//   새 점은 자유 절점이라 그 자리에서 매끄럽게 한 번 더 옮겨 본다. 두른 사면체들의 최소 척도 야코비안이 오를 때만(둘레에 뒤집힌 것이 없으면
//   목표 밑 사면체 수도 늘지 않을 때만) 받고, 아니면 되돌린다.
//   겉면 · 겉면에 닿은 모서리는 가르지 않는다(가르면 패치 밖 사면체까지 갈라야 한다).
// ★예전 나눔은 목표 밑 사면체마다 중심점을 넣어 넷으로 갈랐다 — 넷 가운데 둘의 척도 야코비안이 부모의 1/4 이라 바깥 반복마다 수가 네 배 ·
//   최소값이 1/4 이 됐다(②).
// -----------------------------------------------------------------------
// parents — 받은 나눔마다 새 점의 부모(모서리 두 끝 · 패치 차례 번호)를 새 점이 붙은 차례대로 적는다(사용자 결정 A3-2)
int splitPass(TetSoup& soup, std::vector<Vector3D>& original, double target, std::vector<std::array<int, 2>>& parents) {
    int splits = 0;
    std::vector<int> bad;
    for (int i = 0; i < soup.size(); ++i)
        if (soup.alive(i) && soup.quality(i) < target) bad.push_back(i);
    for (int t : bad) {
        if (!soup.alive(t)) continue;
        const PatchTet T = soup.tet(t);
        std::array<int, 6> order{0, 1, 2, 3, 4, 5};
        auto len = [&](int e) {
            return (soup.nodes()[T.n[LOCAL_EDGE[e][0]]].position - soup.nodes()[T.n[LOCAL_EDGE[e][1]]].position).magnitude();
        };
        std::stable_sort(order.begin(), order.end(), [&](int x, int y) { return len(x) > len(y); });
        for (int e : order) {
            const int p = T.n[LOCAL_EDGE[e][0]], q = T.n[LOCAL_EDGE[e][1]];
            const std::vector<int> sh = soup.shell(p, q);
            if (!soup.interiorEdge(p, q, sh) || soup.anyOdd(sh)) continue;
            const double oldMin = soup.minQuality(sh);

            PatchNode mn;
            mn.position = (soup.nodes()[p].position + soup.nodes()[q].position) * 0.5;
            mn.isFixed = false;
            mn.tangentNormal = Vector3D();
            mn.moveTolerance = 0.0;
            const int m = (int)soup.nodes().size();
            soup.nodes().push_back(mn);
            original.push_back(mn.position);

            const std::vector<int>& killed = sh;
            std::vector<int> born;
            for (int i : killed) soup.kill(i);
            for (int i : killed) {
                PatchTet A = soup.tet(i), B = soup.tet(i);
                for (int k = 0; k < 4; ++k) {
                    if (A.n[k] == q) A.n[k] = m;
                    if (B.n[k] == p) B.n[k] = m;
                }
                born.push_back(soup.add(A));
                born.push_back(soup.add(B));
            }
            for (int it = 0; it < 8; ++it)
                if (!smoothNode(soup, m, original[m])) break;
            const double newMin = soup.minQuality(born);
            // 둘레에 뒤집힌 사면체가 없으면 목표 밑 사면체 수도 늘지 않아야 한다 — 최소값만 보면 나쁜 둘레 하나가 조금 나은 나쁜 자식 여럿이
            // 됐다(안쪽만 흔든 Kuhn 6³ face 고리 — 목표 밑 340 → 358). 뒤집힌 것을 푸는 나눔은 수가 늘어도 받는다
            int badBefore = 0, badAfter = 0;
            for (int i : killed) badBefore += soup.quality(i) < target;
            for (int i : born) badAfter += soup.quality(i) < target;
            const bool countOk = oldMin <= 0.0 || badAfter <= badBefore;
            if (countOk && newMin > POSITIVE && newMin > oldMin + GAIN) {
                ++splits;
                parents.push_back({p, q});
                break;
            }
            // 되돌린다 — 새 사면체를 죽이고 옛 것을 제 번호로 되살린다(새 점은 아무도 안 쓰니 떼어 낸다)
            for (int i : born) soup.kill(i);
            for (int i : killed) soup.revive(i);
            soup.nodes().pop_back();
            original.pop_back();
        }
    }
    return splits;
}

}  // namespace

RemeshResult LocalImproveRemesher::run(const RemeshTask& task) {
    RemeshResult result;
    result.nodes = task.nodes;

    const size_t inputNodeCount = task.nodes.size();
    // 겉면 자유 절점의 이동 거리 기준(처음 자리) — 나눔이 붙인 점은 그 점이 생긴 자리
    std::vector<Vector3D> original(inputNodeCount);
    for (size_t i = 0; i < inputNodeCount; ++i) original[i] = task.nodes[i].position;

    TetSoup soup(result.nodes, task.originalTets, task.outsideEdges);

    double minBefore = std::numeric_limits<double>::max();
    for (const auto& t : task.originalTets) minBefore = std::min(minBefore, soup.quality(t));
    result.minJacBefore = (minBefore == std::numeric_limits<double>::max()) ? 0.0 : minBefore;

    int totalSmoothMoves = 0, totalFlips = 0, totalSplits = 0;
    auto smooth = [&]() {
        int sum = 0;
        for (int s = 0; s < task.laplacianIters; ++s) {
            const int m = smoothPass(soup, original);
            sum += m;
            if (m == 0) break;
        }
        totalSmoothMoves += sum;
        return sum;
    };

    // Outer loop: smoothing -> flips (2-3 · 3-2, until none) -> smoothing -> split -> smoothing — every operation only when it
    // raises the worst scaled Jacobian of the tets it touches.
    for (int outer = 0; outer < task.maxOuterIters; ++outer) {
        int changed = smooth();

        int flips = 0;
        for (int round = 0; round < 8; ++round) {
            const int f = flip23Pass(soup, task.minJacobianTarget) + flip32Pass(soup, task.minJacobianTarget);
            flips += f;
            if (f == 0) break;
        }
        totalFlips += flips;
        changed += flips;
        if (flips > 0) changed += smooth();

        if (task.allowSubdivide) {
            const int s = splitPass(soup, original, task.minJacobianTarget, result.newNodeParents);
            totalSplits += s;
            changed += s;
            if (s > 0) changed += smooth();
        }
        if (changed == 0) break;
    }

    result.tets = soup.aliveTets();

    double minAfter = std::numeric_limits<double>::max();
    for (const auto& t : result.tets) minAfter = std::min(minAfter, soup.quality(t));
    result.minJacAfter = (minAfter == std::numeric_limits<double>::max()) ? 0.0 : minAfter;

    result.newNodeCount   = (int)(result.nodes.size() - inputNodeCount);
    result.subdivideCount = totalSplits;
    result.smoothMoves    = totalSmoothMoves;
    result.swapCount      = totalFlips;
    result.success        = true;

    std::ostringstream msg;
    msg << "LocalImprove: smoothMoves=" << totalSmoothMoves
        << " flips=" << totalFlips
        << " splits=" << totalSplits
        << " newNodes=" << result.newNodeCount
        << " scaledJac " << result.minJacBefore << " -> " << result.minJacAfter;
    result.message = msg.str();
    return result;
}

}  // namespace remesh
}  // namespace KooRemapper
