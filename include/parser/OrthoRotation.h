// 옵션 변형 `_ORTHO` 의 재질 방향(A · D 줄)을 요소의 국소 회전(변형 전후 요소 틀)으로 돌리는 공용 도우미 — map · bend · unfold · warpage 가 쓴다
#pragma once
// 왜 있나 (2026-12-04 · 사용자 결정 「형상과 함께 돌린다」). `*ELEMENT_SOLID_ORTHO` 의 Card 4 · 5 는 재질 축을 정하는 **전역** 벡터 a · d 다
// (Vol_I *ELEMENT_SOLID Remark 5 · 그림 19-33 「The computed axes do not depend on the element」). 형상을 굽히거나 펴는 op 이 절점만 옮기고
// a · d 를 원문 그대로 두면 재질 축이 굽은 판을 따라가지 않는다. 이제 요소마다 변형 전후 코너 좌표로 국소 회전 R 을 재 a · d 를 R 로 돌린다.
//   · R — 요소 틀(LS-DYNA 가 솔리드 재질 축 AOPT = 0 에 쓰는 절점 1 · 2 · 4 의 틀: x = n1→n2, z = x × (n1→n4), y = z × x)을 변형 전 · 후에
//     세우고 R = T_후 · T_전ᵀ. 틀의 절점은 **변형 전 요소의 차례**로 고르고 좌표는 같은 절점 번호로 찾는다 — 절점 차례가 바뀐 산출(unfold 는
//     격자 차례로 다시 늘어놓는다 · map 은 부호를 맞추려 연결을 뒤집을 수 있다)에도 같은 세 절점이다. 그래서 돌린 a 는 변형된 요소 틀에서 변형
//     전 요소 틀에서와 같은 성분이다(법선만 옮기는 굽힘의 전단 꼴 요소도 n1→n2 모서리를 따라 돈다)
//   · d 가 영벡터면 A1 은 BETA 각(요소 기준 — AOPT 가 정한 축을 c 축으로 돌리는 각)이다 — 돌리지 않는다(같은 까닭으로 두께 셸 `_BETA` 의
//     각도 돌리지 않는다 — 요소의 국소 축에서 잰 각이라 요소와 함께 이미 돈다)
//   · 쓰는 꼴 — 원문이 콤마 줄이면 콤마로, 아니면 실수 칸 폭(realFieldWidth — 표준 · i10 16 · long 20)에 맞춘 지수 꼴. a · d 의 크기는
//     그대로다(LS-DYNA 가 안에서 정규화한다)

#include "core/Mesh.h"
#include "core/Vector3D.h"
#include "parser/DeckScan.h"
#include "parser/ElementCardLayout.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>

namespace KooRemapper {
namespace ortho_rot {

// 요소 틀 — 절점 1 · 2 · 4 의 좌표로(x = n1→n2, z = x × (n1→n4), y = z × x · 열이 축). 셋이 한 줄이면 false
inline bool elementFrame(const Vector3D& p1, const Vector3D& p2, const Vector3D& p4, double T[3][3]) {
    double x[3] = {p2.x - p1.x, p2.y - p1.y, p2.z - p1.z};
    const double v[3] = {p4.x - p1.x, p4.y - p1.y, p4.z - p1.z};
    double z[3] = {x[1] * v[2] - x[2] * v[1], x[2] * v[0] - x[0] * v[2], x[0] * v[1] - x[1] * v[0]};
    const double nx = std::sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2]);
    const double nz = std::sqrt(z[0] * z[0] + z[1] * z[1] + z[2] * z[2]);
    if (!(nx > 1e-300) || !(nz > 1e-12 * nx * std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]))) return false;
    for (int k = 0; k < 3; ++k) { x[k] /= nx; z[k] /= nz; }
    const double y[3] = {z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]};
    for (int r = 0; r < 3; ++r) { T[r][0] = x[r]; T[r][1] = y[r]; T[r][2] = z[r]; }
    return true;
}

// 국소 회전 — 변형 전 · 후 요소 틀로 R = T_후 · T_전ᵀ. 틀을 세울 수 없으면(세 절점이 한 줄) false. mirror 면(요소가 1-2-4 평면의 반대쪽에 놓였다)
// 거울까지 담아 R = T_후 · diag(1, 1, -1) · T_전ᵀ — 두 틀은 늘 오른손이라 틀만으로는 거울을 모른다(map 의 뒤집기가 평면 밖 성분의 부호를 틀렸다 ·
// 2026-12-22)
inline bool frameRotation(const Vector3D b[3], const Vector3D a[3], double R[3][3], bool mirror = false) {
    double T0[3][3], T1[3][3];
    if (!elementFrame(b[0], b[1], b[2], T0) || !elementFrame(a[0], a[1], a[2], T1)) return false;
    for (int r = 0; r < 3; ++r)
        for (int c = 0; c < 3; ++c) {
            R[r][c] = 0.0;
            for (int k = 0; k < 3; ++k) R[r][c] += (mirror && k == 2 ? -1.0 : 1.0) * T1[r][k] * T0[c][k];
        }
    return true;
}

// 실수 하나를 칸 폭 w 에 — 지수 꼴(자릿수를 줄여 칸에 넣는다 · 앞에 빈칸 하나를 남겨 칸끼리 붙지 않게 — 공백으로 가르는 읽기도 읽는다)
inline std::string fitReal(double v, int w) {
    char buf[64];
    for (int p = std::max(1, w - 8); p >= 1; --p) {
        std::snprintf(buf, sizeof(buf), "%*.*e", w, p, v);
        const std::string t(buf);
        if (static_cast<int>(t.size()) <= w && t[0] == ' ') return buf;
    }
    std::snprintf(buf, sizeof(buf), "%*.1e", w, v);
    return buf;
}

// 원문 줄의 앞 세 칸(실수 칸 폭 realFieldWidth(fw) · 콤마면 자유형식)
inline bool readTriple(const std::string& line, int fw, double v[3]) {
    const auto f = deckscan::cardFields(line, line.find(',') != std::string::npos ? fw : realFieldWidth(fw));
    for (int k = 0; k < 3; ++k) {
        v[k] = 0.0;
        if (static_cast<size_t>(k) >= f.size() || f[static_cast<size_t>(k)].empty()) continue;
        const std::string& t = f[static_cast<size_t>(k)];
        char* end = nullptr;
        std::string s = t;
        for (char& ch : s) if (ch == 'd' || ch == 'D') ch = 'e';
        v[k] = std::strtod(s.c_str(), &end);
        if (end != s.c_str() + s.size()) return false;
    }
    return true;
}

inline std::string writeTriple(const std::string& like, int fw, const double v[3]) {
    if (like.find(',') != std::string::npos) {
        char buf[128];
        std::snprintf(buf, sizeof(buf), "%.10g,%.10g,%.10g", v[0], v[1], v[2]);
        return buf;
    }
    const int w = realFieldWidth(fw);
    return fitReal(v[0], w) + fitReal(v[1], w) + fitReal(v[2], w);
}

// A · D 줄을 R 로 돌린다 — 못 읽거나 d 가 영벡터(A1 = BETA)면 false · 줄 그대로
inline bool rotatePair(std::string& aLine, std::string& dLine, const double R[3][3], int fw) {
    double a[3], d[3];
    if (!readTriple(aLine, fw, a) || !readTriple(dLine, fw, d)) return false;
    if (d[0] == 0.0 && d[1] == 0.0 && d[2] == 0.0) return false;
    double ra[3] = {}, rd[3] = {};
    for (int r = 0; r < 3; ++r)
        for (int c = 0; c < 3; ++c) { ra[r] += R[r][c] * a[c]; rd[r] += R[r][c] * d[c]; }
    aLine = writeTriple(aLine, fw, ra);
    dLine = writeTriple(dLine, fw, rd);
    return true;
}

// 그 변형 키워드(정규화 — `Mesh::variantKeywords`)가 솔리드 `_ORTHO` 인가 · 덧카드 수(ORTHO 의 A · D 는 덧카드의 앞 두 줄)
inline bool isOrthoKeyword(const std::string& kw) {
    if (kw.rfind("*ELEMENT_SOLID", 0) != 0) return false;
    const ElementKeywordInfo info = parseElementKeyword(kw);
    if (info.family != ElemFamily::SOLID) return false;
    return ("_" + kw + "_").find("_ORTHO_") != std::string::npos;
}

// R 이 항등에 가깝나(돌리지 않아도 되나)
inline bool nearIdentity(const double R[3][3]) {
    for (int r = 0; r < 3; ++r)
        for (int c = 0; c < 3; ++c)
            if (std::fabs(R[r][c] - (r == c ? 1.0 : 0.0)) > 1e-12) return false;
    return true;
}

// 요소 하나 — 절점 ids(변형 전 차례 · 여덟 칸)의 전 · 후 자리로 잰 회전으로 A · D 줄을 돌린다. Same — 돌 것이 없다(항등 · d 가 영벡터 = BETA 각 ·
// 못 읽는 줄), NoFrame — 요소 틀(절점 1 · 2 · 4)을 세울 수 없다(줄 그대로)
enum class Turn { Done, Same, NoFrame };
inline Turn turnElement(const std::array<int, 8>& ids, const std::function<bool(int, Vector3D&)>& before,
                        const std::function<bool(int, Vector3D&)>& after, int fw, std::string& aLine, std::string& dLine) {
    Vector3D b[3], a[3];
    bool ok = true;
    const int pick[3] = {ids[0], ids[1], ids[3]};   // 절점 1 · 2 · 4 — 사면체([n1 n2 n3 n4 n4 …]) · 쐐기도 그 자리
    for (int k = 0; k < 3 && ok; ++k) ok = pick[k] > 0 && before(pick[k], b[k]) && after(pick[k], a[k]);
    // 거울인가 — 요소의 무게중심이 1-2-4 평면의 어느 쪽인지가 앞뒤로 다르다
    double side[2] = {0.0, 0.0};
    for (int nid : std::set<int>(ids.begin(), ids.end())) {
        Vector3D p0, p1;
        if (!ok || nid <= 0 || !before(nid, p0) || !after(nid, p1)) continue;
        side[0] += (p0 - b[0]).dot((b[1] - b[0]).cross(b[2] - b[0]));
        side[1] += (p1 - a[0]).dot((a[1] - a[0]).cross(a[2] - a[0]));
    }
    double R[3][3];
    if (!ok || !frameRotation(b, a, R, side[0] * side[1] < 0.0)) return Turn::NoFrame;
    if (nearIdentity(R)) return Turn::Same;
    return rotatePair(aLine, dLine, R, fw) ? Turn::Done : Turn::Same;
}

// 메시의 `_ORTHO` 변형 요소마다 — before(nid, p) · after(nid, p) 로 전 · 후 좌표를 얻어 요소 틀의 회전으로 돌린 덧카드(앞 두 줄 A · D 만 고친
// 사본)를 out[eid] 에 둔다(메시는 고치지 않는다 — 부르는 쪽이 제 쓰기 길에 싣는다). 틀의 절점 1 · 2 · 4 는 orderMesh(변형 전 메시)의 그
// 요소 차례에서 고른다. want(eid) 가 있으면 그 요소만. 못 돈 요소(틀을 못 세움)는 failed 에. R 이 항등이거나 d 가 영벡터(A1 = BETA)면
// 싣지 않는다(원문 그대로). 실은 요소 수를 돌려준다
inline size_t rotateOrthoElements(const Mesh& m, const Mesh& orderMesh, const std::function<bool(int, Vector3D&)>& before,
                                  const std::function<bool(int, Vector3D&)>& after,
                                  std::unordered_map<int, std::vector<std::string>>& out, std::vector<int>* failed = nullptr,
                                  const std::function<bool(int)>& want = {}) {
    size_t n = 0;
    for (const auto& [eid, v] : m.elementVariants) {
        if (want && !want(eid)) continue;
        if (v.kw < 0 || static_cast<size_t>(v.kw) >= m.variantKeywords.size() || v.extra.size() < 2) continue;
        if (!isOrthoKeyword(m.variantKeywords[static_cast<size_t>(v.kw)])) continue;
        auto it = orderMesh.elements.find(eid);
        if (it == orderMesh.elements.end()) continue;
        std::vector<std::string> ex = v.extra;
        const Turn t = turnElement(it->second.nodeIds, before, after, v.fw, ex[0], ex[1]);
        if (t == Turn::NoFrame && failed) failed->push_back(eid);
        if (t == Turn::Done) {
            out[eid] = std::move(ex);
            ++n;
        }
    }
    return n;
}

}  // namespace ortho_rot
}  // namespace KooRemapper
