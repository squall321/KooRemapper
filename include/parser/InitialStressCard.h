// *INITIAL_STRESS_SOLID · _SHELL 카드 1 — 매뉴얼 그대로 I10×8 을 한 곳에서 쓴다(덱 내장·.dynain·cclip 공용)
#pragma once

#include <cstdio>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
namespace initial_stress {

// 왜 한 곳인가 (2026-10-16). 이 카드를 쓰는 자리가 넷(DynainWriter · ModelAssembler 의 덱 내장과 .dynain ·
// cclip)이었고 넷 다 `I10 + I8×5` 로 썼다. 매뉴얼은 카드 1 을 **I10×8** 로 둔다 —
// EID NINT NHISV LARGE IVEFLG IALEGP NTHINT NTHHSV(Vol_I `*INITIAL_STRESS_SOLID` Card 1, 190153 근처).
// 8칸 묶음은 지금 값(NINT=1 · 나머지 0)에서는 10칸 창에 우연히 들어가 맞게 읽혔지만, 다섯째·여섯째 칸
// (머리 주석은 옛 이름 `ics`·`ncomp` 였다)이 0 이 아니게 되는 날 IVEFLG 가 틀리게 읽힌다. 값은 그대로다.
inline const char* card1Comment() {
    return "$#     eid      nint     nhisv     large    iveflg    ialegp    nthint    nthhsv";
}

// 이력변수 0 · 작은 꼴(LARGE=0). 적분점은 하나(NINT=1)가 기본이고, warpage 의 두께 방향 한 층 ELFORM 2 솔리드만 8 이다(2026-12-03 —
// 그 뒤에 Card 2 가 NINT 장 온다 · 점 차례는 ElementResult::ipStress).
inline std::string card1(long long eid, int nint = 1) {
    char buf[96];
    std::snprintf(buf, sizeof(buf), "%10lld%10d%10d%10d%10d%10d%10d%10d", eid, nint, 0, 0, 0, 0, 0, 0);
    return buf;
}

// *INITIAL_STRESS_SHELL 카드 1 도 같다 (2026-11-22). 덱 내장 · .dynain · cclip 셋이 `I10 + I8×7` 로 써서 여섯째 값(LARGE)이
// 다섯째 10칸 창(NTENSR)에 들어가 그 칸이 「0       0」 이었다. 매뉴얼은 EID NPLANE NTHICK NHISV NTENSR LARGE NTHINT NTHHSV 의
// **I10×8** 이다(Vol_I `*INITIAL_STRESS_SHELL` Card 1). 값은 그대로다.
inline const char* shellCard1Comment() {
    return "$#     eid    nplane    nthick     nhisv    ntensr     large    nthint    nthhsv";
}

// 면내 적분점 하나(NPLANE=1) · 두께 적분점 둘(NTHICK=2 — 위 · 아래) · 나머지 0.
inline std::string shellCard1(long long eid) {
    char buf[96];
    std::snprintf(buf, sizeof(buf), "%10lld%10d%10d%10d%10d%10d%10d%10d", eid, 1, 2, 0, 0, 0, 0, 0);
    return buf;
}

// 응력을 한 벌로 쓰는 법 — 응력을 더해 쓰는 op 들이 함께 쓰는 글
inline const char* oneRunHow() {
    return "한 벌로 쓰려면 앞 단계와 이번 단계를 한 assemble 의 operations 에 차례로 적어, 초기 응력이 없던 처음 덱에서 한 번에 돌린다"
           "(요소마다 두 응력을 더한 카드 한 장이 나온다)";
}

// ★한 요소에 초기 응력 카드가 두 벌(2026-12-23 · 사용자 결정 「경고한다」) — 이미 카드를 가진 덱에 응력을 쓰는 op 을 또 돌리면 새 카드가 더해진다. 덱은 그대로 쓰고
// 몇 개 요소가 그런지와 한 번에 돌리는 법을 말한다(솔버가 둘을 더하는지 하나만 쓰는지는 재지 않았다). 응력을 쓰는 길이 모두 이 표를 쓴다
struct Carried {
    std::set<int> solid, shell;   // 덱에 이미 있는 카드의 요소(솔리드 1 과 셸 1 은 다른 요소다)
    int unread = 0;               // 요소를 읽지 못한 블록 — 세트로 적은 카드(`_SET`) · 길이가 맞지 않는 블록
    std::string file;             // 그런 카드가 든 첫 인클루드(없으면 빈 글)
    // 덱 줄(첫 *END 앞)을 훑어 더한다. file 은 인클루드의 이름(주 덱이면 빈 글)
    void add(const std::vector<std::string>& lines, int deckFw, const std::string& file = std::string());
    // 이번에 쓴 요소와 겹치면 경고 글, 아니면 빈 글. how 는 한 벌로 쓰는 법
    std::string doubledWhy(const std::set<int>& solids, const std::set<int>& shells, const std::string& how) const;
};

// 덱 파일(과 그 인클루드 닫힘)을 읽어 같은 것을 답한다 — 덱 줄을 들고 있지 않은 단독 op(squeeze · prestress)이 쓴다. 솔리드만 쓴다
std::string doubledInDeck(const std::string& deckPath, const std::set<int>& solids, const std::string& how);

}  // namespace initial_stress
}  // namespace KooRemapper
