// merge 가 섞는 재질의 밀도 · E · 푸아송비와 열팽창 카드를 읽고 섞고 쓰는 공용 자 — 단독 merge 와 assemble 의 merge 가 같은 답을 낸다
#pragma once

#include <cstddef>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
namespace include_closure { struct File; }
namespace mergemat {

// 왜 이 단위가 있나 (2026-12-23). 두 merge 의 읽는 자가 따로여서 단독은 모르는 재질을 거절했고 assemble 은 넷째 칸을 무조건 PR 로 읽었다
// (*MAT_LOW_DENSITY_FOAM 의 LCID 73.5 가 푸아송비가 되었다 · rc 0). 열팽창 카드는 둘 다 첫 칸을 MID 로, α 를 매뉴얼에 없는 둘째 줄로 읽고 썼다.

struct Material {
    std::string type;               // *MAT_ 를 뗀 이름
    double E = 0, nu = 0, rho = 0;
    std::string why;                // 섞을 수 없는 까닭(빈 글자 = 섞을 수 있다)
};
// 덱의 구조 재질(MID → 값) — 칸은 재질 표(export/rules/materials.inc)가 안다. 076 은 BETAI 0 인 GI 의 합, 006 은 GI 로 다 풀린 뒤의 E 를 셈한다.
// 두 번 정의한 MID 는 뒤 것을 쓴다. log 에는 읽지 않은 열 재질 · 덧붙임(*MAT_ADD_*) 키워드
std::map<int, Material> materials(const std::vector<std::string>& lines, std::vector<std::string>* log = nullptr);
// 그 MID 를 섞을 수 없는 까닭(빈 글자 = 섞을 수 있다)
std::string materialWhy(const std::map<int, Material>& mats, int mid);
// 강체 재질(*MAT_RIGID · *MAT_RIGID_DISCRETE) 파트를 섞으면 경고 글(없으면 빈 글자) — 합친 파트는 탄성 재질이다
std::string rigidWarning(const std::map<int, Material>& mats, const std::map<int, double>& pidVolume, const std::map<int, int>& midOf);

// *MAT_ADD_THERMAL_EXPANSION(Vol_II 2-139) — PID · LCID · MULT. LCID 가 0 이면 계수는 상수이고 그 값이 MULT 다. 자료 카드는 한 장이다
struct Expansion {
    int id = 0;                     // 첫 칸 — PID. 옛 꼴이면 MID(0 = 번호로 읽지 못했다)
    long long lcid = 0;
    double mult = 0;
    bool old = false;               // 2026-12-23 전의 merge 가 쓴 꼴 — LCID 0 · MULT 1.0 에 α 가 둘째 줄
    std::string why;                // 계수를 읽지 못한 까닭
    size_t keyword = 0, first = 0, last = 0;   // 키워드 줄 · 이 카드의 첫 줄과 끝 줄
};
std::vector<Expansion> expansions(const std::vector<std::string>& lines, int deckFw);

// 재질 카드 한 장의 밀도 · E · 푸아송비 칸 — 칸의 자리는 재질 표(export/rules/materials.inc)가 안다. 값으로 쓰지 못하는 칸의 처리는 부르는 쪽이 정한다(merge 는
// 빈 E 를 0 으로 보고 거절하고 · 초기 응력은 까닭을 칸마다 적고 · modelmeta 는 빈 PR 을 0 으로 읽는다)
struct Cell {
    enum class Kind { Blank, Number, Variable, Text } kind = Kind::Blank;   // Variable — `&이름` 이나 `<식>` 이 든 칸
    double v = 0;
    std::string text;
};
struct ElasticCard {
    bool known = false;             // 그 칸들의 자리를 아는 재질인가
    std::string name;               // 표준 이름 — 번호 이름을 풀고 _TITLE 을 뗐다(*MAT_024 → *MAT_PIECEWISE_LINEAR_PLASTICITY)
    Cell rho, E, nu;
};
ElasticCard elasticCard(const std::string& keyword, const std::string& card1, int width);
// 리더(KFileReader)가 E · nu 를 읽는 종류(001 · 006 · 020 · 024)인데 이 카드에서는 값이 나오지 않는 까닭 — "value_not_read"(칸이 글이나 못 푼 변수) ·
// "e_not_known"(E, 006 은 BULK · GI 가 0 이하거나 빈 칸). 그 종류가 아니면 빈 글이다(카드의 칸을 읽지 않는 재질과 가른다 · 2026-12-28)
std::string noElasticReason(const std::string& keyword, const std::string& card1, int width);
// *MAT_027(MOONEY-RIVLIN) Card 2 의 LCID 칸 글 — 비었거나 0 이면 빈 글이다. 곡선을 주면 LS-DYNA 가 그것에 맞춘 값을 쓰고 Card 1 의 A · B 는 버린다(Vol_II 2-279)
std::string rubberCurve(const std::string& card2, int width);
// 줄에 든 `&변수` · `<식>`(Vol_I 36-9)을 params(덱 어디서든 모은 *PARAMETER 블록 — 키워드 줄이 제 칸 폭을 말한다)의 값으로 적는다 — 값의 규칙은 덱 내보내기와 같은 자
// (`solver_export::resolveParameters`). 정의가 없는 이름은 글자 그대로 둔다. 모은 줄은 덱에서의 차례와 파일을 잃으므로 이름마다 가린다 — 정의가 모두 같은 값인 이름만
// 풀고, 값이 갈리거나 *PARAMETER_LOCAL 로 정의한 이름은 풀지 않는다(그 이름을 쓰는 식도). 다른 이름의 정의는 묻지 않는다(2026-12-26)
std::vector<std::string> withParameterValues(const std::vector<std::string>& lines, const std::vector<std::string>& params, bool counting = false);   // counting — 번호를 세려고 푼다(`Deck::counting`)
// 줄 묶음에서 *PARAMETER 블록만 — 키워드 끝에 칸 폭의 부호(`+` 20 · `-` 10)를 달아 out 에 잇는다. deckFw — 그 줄들의 덱 폭
void parameterBlocks(const std::vector<std::string>& lines, int deckFw, std::vector<std::string>& out);
// 주 덱(경로)이 끌어온 파일들의 *PARAMETER 블록을 out 에 잇는다 — 줄을 담지 않고 흘려 읽는다. mainFw — 주 덱의 폭(제 *KEYWORD 가 없는 파일이 물려받는다)
void includedParameterBlocks(const std::string& mainDeck, int mainFw, std::vector<std::string>& out);
// 흘려 읽으며 담은 카드 줄(폭 deckFw)의 `&변수` · `<식>` 을 그 덱(주 덱 경로 — 인클루드까지)의 값으로 적는다. 줄 수와 칸 자리는 그대로다. 그런 줄이 없으면 덱을 다시 읽지 않는다
std::vector<std::string> solvedAgainstDeck(const std::vector<std::string>& lines, const std::string& mainDeck, int deckFw);
// 번호를 `&변수` · `<식>` 으로 적은 카드의 값 판 — 주 덱과 인클루드(`readScan` 이 담은 줄)에서 그런 줄이 든 블록만 베껴 값으로 적는다(맨 앞은 주 덱의 *KEYWORD · 없으면 빈
// 목록). 새 번호를 정하는 쪽이 인클루드 파일 하나처럼 더 센다(`Closure::solved`). 값은 그 파일의 정의(_LOCAL 포함)를 먼저, 없으면 덱 전체의 것을 쓴다. 정의마다 값이 다른
// 이름은 다른 파일의 값마다 한 벌씩 담는다 — 넘치게 세면 번호가 더 위로 갈 뿐이다. 번호로 덱을 막는 쪽은 guess 를 꺼 값이 하나로 정해지는 것만 받는다
std::vector<std::string> solvedCards(const std::vector<std::string>& mainLines, const std::vector<include_closure::File>& files, bool guess = true);

using PidsOfMid = std::function<std::vector<int>(int)>;   // 그 MID 를 쓰는 파트들
// 그 파트의 것인가. 옛 꼴의 첫 칸은 MID 다 — 그 MID 를 쓰는 파트가 덱에 없으면 PID 로 본다
bool owns(const Expansion& e, int pid, int mid, const PidsOfMid& pidsOfMid);

// 합친 파트의 계수 — 파트마다의 부피 몫으로 섞는다(카드가 없는 파트는 0). LCID 가 다 같으면 그 곡선을 두고 배율만 섞고, 갈리면 까닭
struct Mixed { bool card = false; long long lcid = 0; double mult = 0; std::string why; };
Mixed mix(const std::vector<Expansion>& all, const std::map<int, double>& pidVolume, const std::map<int, int>& midOf, const PidsOfMid& pidsOfMid);
std::string text(const Mixed& m);            // 콘솔에 적는 말 — 「2.0250E-05」 · 「LCID 7 x 1.7500E+00」
std::string card(int pid, const Mixed& m);   // 합친 파트의 카드(표준 폭 · 줄 끝까지) — card 가 거짓이면 빈 글자
// 옛 꼴 · PID 를 읽지 못한 카드가 있으면 경고 글(없으면 빈 글자)
std::string expansionWarning(const std::vector<Expansion>& all);
// 요소가 다 옮겨 간 파트(dead)의 카드 줄 — 블록의 카드가 다 들면 키워드 · 제목째. cards 에는 카드마다 첫 줄. left 에는 남기되 첫 칸(MID)을 PID 로 보고
// 옮기면 안 되는 옛 꼴 카드(그 MID 를 합치지 않은 파트도 쓴다)
std::set<size_t> absorbed(const std::vector<Expansion>& all, const std::set<int>& dead, const PidsOfMid& pidsOfMid, std::vector<size_t>& cards, std::vector<size_t>& left);

}  // namespace mergemat
}  // namespace KooRemapper
