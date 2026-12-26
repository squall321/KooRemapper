// merge 가 기둥으로 합칠 수 있는 묶음인지와 합친 요소가 뒤집히지 않았는지를 재는 공용 자 — 단독 merge 와 assemble 의 merge 가 같은 답을 낸다
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace KooRemapper {
namespace mergeshape {

// 합친 육면체의 섹션 ELFORM — 부모의 변환 옵션을 물려받으면 그 옵션이 짓는 차수의 요소식이어야 한다(Vol_I *ELEMENT_SOLID Remark 1 · *SECTION_SOLID 23 · 24 · 29).
// 예전엔 늘 1 이라 옵션과 섹션이 어긋난 덱을 냈다(2026-12-26)
inline int sectionElform(const std::string& keyword) {
    if (keyword.find("_H8TOH20") != std::string::npos) return 23;
    if (keyword.find("_H8TOH27") != std::string::npos) return 24;
    return keyword.find("_H8TOH64") != std::string::npos ? 29 : 1;
}

// 쌓는 방향의 아래 · 위 면(절점 넷씩)이 저마다 면(서로 다른 절점 셋 이상)이고 절점을 나눠 쓰지 않나. 육면체와 그 방향으로 선 쐐기가 참이다 — 사면체 ·
// 피라미드 · 누운 쐐기는 한쪽이 모서리나 점이고 셸은 위 면이 없다. 예전엔 이들도 기둥으로 이어 뒤집힌 육면체를 rc 0 으로 냈다
inline bool stackable(const int lo[4], const int hi[4]) {
    std::set<int> l(lo, lo + 4), h(hi, hi + 4);
    if (l.size() < 3 || h.size() < 3 || *l.begin() <= 0 || *h.begin() <= 0) return false;
    return std::none_of(l.begin(), l.end(), [&](int n) { return h.count(n) > 0; });
}

// 기둥의 한 칸 — 그 요소의 아래 · 위 면. lo[i] 와 hi[i] 는 요소의 모서리로 이어진 절점이다
struct Cell { std::array<int, 4> lo{}, hi{}; };

// 여덟 절점 육면체(모서리가 겹친 쐐기 꼴도)의 2x2x2 가우스점 detJ — 가장 작은 · 가장 큰 값과 합(= 부피)
struct Jac { double least = 0, most = 0, sum = 0; };
template <class Coord>
Jac gaussJacobian(const std::array<int, 4>& bot, const std::array<int, 4>& top, const Coord& at) {
    static const int S[8][3] = {{-1, -1, -1}, {1, -1, -1}, {1, 1, -1}, {-1, 1, -1}, {-1, -1, 1}, {1, -1, 1}, {1, 1, 1}, {-1, 1, 1}};
    double x[8][3];
    Jac j;
    for (int n = 0; n < 8; ++n)
        for (int k = 0; k < 3; ++k) x[n][k] = at(n < 4 ? bot[n] : top[n - 4], k);
    for (int g = 0; g < 8; ++g) {
        const double r = S[g][0] / std::sqrt(3.0), s = S[g][1] / std::sqrt(3.0), t = S[g][2] / std::sqrt(3.0);
        double J[3][3] = {};
        for (int n = 0; n < 8; ++n) {
            const double a = 1 + S[n][0] * r, b = 1 + S[n][1] * s, c = 1 + S[n][2] * t;
            const double dn[3] = {S[n][0] * b * c / 8, a * S[n][1] * c / 8, a * b * S[n][2] / 8};
            for (int i = 0; i < 3; ++i)
                for (int k = 0; k < 3; ++k) J[i][k] += dn[i] * x[n][k];
        }
        const double d = J[0][0] * (J[1][1] * J[2][2] - J[1][2] * J[2][1]) - J[0][1] * (J[1][0] * J[2][2] - J[1][2] * J[2][0]) +
                         J[0][2] * (J[1][0] * J[2][1] - J[1][1] * J[2][0]);
        j.least = g ? std::min(j.least, d) : d;
        j.most = g ? std::max(j.most, d) : d;
        j.sum += d;
    }
    return j;
}
template <class Coord>
double cellVolume(const Cell& c, const Coord& at) { return std::abs(gaussJacobian(c.lo, c.hi, at).sum); }

// 아래에서 위로 쌓인 칸들을 잇는 육면체 하나. 아래 면은 쌓는 방향에서 본 각도 차례로 세우고, 위 면의 짝은 **요소의 모서리를 따라 올라가** 찾는다 — 예전엔
// 쌓는 방향에서 본 자리가 가까운 절점과 짝지어, 기둥이 반 칸 넘게 기울거나 휘면 위 · 아래가 꼬인 육면체가 되었다. 부모가 모두 성한데 합친 요소가
// 꼬이거나 뒤집히면 거짓이다. volume 에 그 육면체의 부피를 더한다
template <class Coord>
bool columnHex(const std::vector<Cell>& col, int dir, const Coord& at, int out[8], double& volume) {
    const int d1 = (dir + 1) % 3, d2 = (dir + 2) % 3;
    const std::array<int, 4>& lo = col.front().lo;
    double cx = 0, cy = 0;
    for (int n : lo) { cx += at(n, d1) / 4; cy += at(n, d2) / 4; }
    std::array<std::pair<double, int>, 4> turn;
    for (int i = 0; i < 4; ++i) turn[i] = {std::atan2(at(lo[i], d2) - cy, at(lo[i], d1) - cx), i};
    std::sort(turn.begin(), turn.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
    std::array<int, 4> idx;
    for (int i = 0; i < 4; ++i) idx[i] = turn[i].second;
    if (std::set<int>(lo.begin(), lo.end()).size() == 4 && (idx[0] - idx[2]) % 2 != 0) idx = {0, 1, 2, 3};   // 옆에서 본 면이라 각도가 뜻이 없다 — 요소의 차례
    std::array<int, 4> bot, top;
    for (int i = 0; i < 4; ++i) {
        bot[i] = lo[idx[i]];
        int n = col.front().hi[idx[i]];
        for (size_t k = 1; k < col.size(); ++k) n = col[k].hi[std::find(col[k].lo.begin(), col[k].lo.end() - 1, n) - col[k].lo.begin()];
        top[i] = n;
    }
    Jac j = gaussJacobian(bot, top, at);
    if (j.least + j.most < 0) {   // 왼손 차례 — 뒤집어 세운다
        std::swap(bot[1], bot[3]);
        std::swap(top[1], top[3]);
        j = {-j.most, -j.least, -j.sum};
    }
    volume += j.sum;
    for (int i = 0; i < 4; ++i) { out[i] = bot[i]; out[i + 4] = top[i]; }
    if (j.least > 0) return true;
    return j.least + j.most > 0 && std::any_of(col.begin(), col.end(), [&](const Cell& c) {   // 부모가 이미 꼬였으면 막지 않는다
        const Jac p = gaussJacobian(c.lo, c.hi, at);
        return p.least <= 0 && p.most >= 0;
    });
}

// 까닭에 적을 요소 목록 — 수 · 파트 · 첫 번호 몇 개
struct Tally {
    size_t n = 0;
    std::set<int> pids;
    std::vector<int> eids;
    void add(int eid, int pid) {
        ++n;
        pids.insert(pid);
        if (eids.size() < 5) eids.push_back(eid);
    }
    std::string text() const {
        std::string p, e;
        for (int v : pids) p += (p.empty() ? "" : " · ") + std::to_string(v);
        for (int v : eids) e += (e.empty() ? "" : ", ") + std::to_string(v);
        return std::to_string(n) + " 개(PID " + p + " · EID " + e + (n > eids.size() ? " …" : "") + ")";
    }
};

inline std::string shapeWhy(const Tally& t, const std::string& dir) {
    return "쌓는 방향(" + dir + ")으로 마주 보는 두 면이 없는 요소 " + t.text() +
           "는 합칠 수 없다 — merge 는 육면체 · 두께 셸과 그 방향으로 선 쐐기만 기둥으로 합친다(사면체 · 피라미드 · 누운 쐐기 · 셸은 못 합친다). 그 파트를 목록에서 "
           "빼거나 육면체로 다시 짠 뒤 합치십시오 — 출력 파일을 쓰지 않았습니다";
}
inline std::string secondOrderWhy(const Tally& t) {
    return "2차 솔리드(20 절점 …) " + t.text() + "는 합치지 않는다 — merge 는 모서리 절점만으로 1차 육면체를 짓는다. 먼저 elform 으로 1차(ELFORM 1 · 2 …)로 내린 뒤 합치십시오 — 출력 파일을 쓰지 않았습니다";
}
inline std::string leftWhy(const Tally& t) {
    return "어느 기둥에도 들지 않은 요소 " + t.text() + "가 남는다 — 같은 면 위에 요소가 겹쳐 있다. 겹친 요소를 고친 뒤 합치십시오 — 출력 파일을 쓰지 않았습니다";
}
inline std::string invertedWhy(const Tally& t) {
    return "합치면 뒤집히거나 꼬이는 기둥의 맨 아래 요소 " + t.text() + " — 아래 면과 위 면을 이은 육면체의 야코비안이 0 이하다(기둥이 심하게 휘거나 비틀렸다). "
           "layers 를 늘리거나 direction 을 바꾸십시오 — 출력 파일을 쓰지 않았습니다";
}

// 합친 부피 — 기둥은 맨 아래 면과 맨 위 면만 곧게 이으므로, 층마다 휜 기둥(감은 전지 · 굽은 판을 휜 쪽으로 합칠 때)은 부피가 원본과 달라진다. 밀도는 원본
// 부피로 섞으므로 질량이 그 비율만큼 틀린다
constexpr double kVolumeWarn = 0.02;
inline std::string volumeText(double before, double after) {
    char b[128];
    std::snprintf(b, sizeof(b), "부피 %.6g → %.6g(원본의 %.2f %%)", before, after, before > 0 ? 100 * after / before : 0.0);
    return b;
}
inline std::string volumeWhy(double before, double after) {
    if (before <= 0 || std::abs(after / before - 1) <= kVolumeWarn) return "";
    return "합친 요소의 " + volumeText(before, after) + " — 휜 기둥을 곧은 육면체로 펴서 부피가 달라졌고 질량도 그만큼 틀린다. layers 를 늘리거나 direction 을 "
           "바꾸면 줄어든다";
}

}  // namespace mergeshape
}  // namespace KooRemapper
