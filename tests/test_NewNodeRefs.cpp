// 새 절점의 부모 절점 규칙(newnoderefs::expand · 사용자 결정 K23 2026-12-14) — 세트 · 초기 속도 · SPC 넓히기와 경고 갈래
#include "TestFramework.h"

#include "parser/NewNodeRefs.h"

#include <sstream>

using namespace KooRemapper;

namespace {
std::vector<std::string> nnLines(const std::string& text) {
    std::vector<std::string> out;
    std::istringstream is(text);
    std::string l;
    while (std::getline(is, l)) out.push_back(l);
    return out;
}
// 주 덱 하나에 expand 를 돌리고 넣을 줄을 그 자리에 넣은 덱을 돌려준다
std::vector<std::string> nnApply(std::vector<std::string> L, const std::vector<newnoderefs::Born>& born, newnoderefs::Result& r,
                                 const std::vector<std::string>* inc = nullptr) {
    std::vector<newnoderefs::Source> src{{&L, true, "주 덱"}};
    if (inc) src.push_back({inc, false, "bc.k"});
    r = newnoderefs::expand(src, 8, born, nullptr);
    for (auto it = r.inserts.rbegin(); it != r.inserts.rend(); ++it)
        if (it->source == 0) L.insert(L.begin() + static_cast<std::ptrdiff_t>(it->after + 1), it->lines.begin(), it->lines.end());
    return L;
}
newnoderefs::Born nb(int id, std::vector<int> parents, const char* op, std::vector<double> w = {}) {
    newnoderefs::Born b;
    b.id = id; b.parents = std::move(parents); b.op = op; b.weights = std::move(w);
    return b;
}
bool nnHas(const std::vector<std::string>& v, const std::string& s) {
    for (const auto& l : v) if (l.find(s) != std::string::npos) return true;
    return false;
}
const char* kNnDeck =
    "*KEYWORD\n"
    "*SET_NODE_LIST_TITLE\nall\n         1       0.0       0.0       0.0       0.0\n         1         2         3         4\n"
    "*SET_NODE_LIST\n         2\n         1         2\n"
    "*INITIAL_VELOCITY_NODE\n         1       0.0       0.0   -2000.0\n         2       0.0       0.0   -1000.0\n"
    "*BOUNDARY_SPC_NODE\n         1         0         1         1         1         0         0         0\n"
    "         2         0         1         0         1         0         0         0\n"
    "*END\n";
}  // namespace

TEST(NewNodeRefs_부모가_모두_든_세트에만_넣는다) {
    newnoderefs::Result r;
    const auto out = nnApply(nnLines(kNnDeck), {nb(101, {1, 2}, "hex20"), nb(102, {2, 3}, "hex20")}, r);
    // 세트 1(1 2 3 4)에 101 · 102 · 세트 2(1 2)에 101 만
    ASSERT_EQ((int)r.setMembers, 3);
    ASSERT_EQ(out[5], std::string("       101       102"));
    ASSERT_EQ(out[9], std::string("       101"));
    ASSERT_TRUE(nnHas(r.messages, "hex20: 부모 절점 규칙 — 새 절점 2 개 · 목록 절점 세트 2 개에 +3(SID 1 +2 · SID 2 +1)"));
}

TEST(NewNodeRefs_초기_속도는_부모_평균_SPC_는_함께_막은_자유도) {
    newnoderefs::Result r;
    const auto out = nnApply(nnLines(kNnDeck), {nb(101, {1, 2}, "refine")}, r);
    ASSERT_EQ((int)r.ivLines, 1);
    ASSERT_EQ((int)r.spcLines, 1);
    ASSERT_TRUE(nnHas(out, "       101       0.0       0.0   -1500.0       0.0       0.0       0.0         0"));
    ASSERT_TRUE(nnHas(out, "       101         0         1         0         1         0         0         0"));   // 1 ∩ 1 · 1 ∩ 0 · 1 ∩ 1
}

TEST(NewNodeRefs_절점_줄이_부모_일부에만_있으면_줄_없이_경고) {
    newnoderefs::Result r;
    nnApply(nnLines(kNnDeck), {nb(101, {1, 3}, "split")}, r);   // 3 은 IV · SPC 줄이 없다
    ASSERT_EQ((int)r.ivLines, 0);
    ASSERT_EQ((int)r.spcLines, 0);
    ASSERT_TRUE(nnHas(r.messages, "[WARN] split: *INITIAL_VELOCITY_NODE 줄을 더하지 않은 새 절점 1 개 — 1 개는 부모 일부에만 줄이 있다"));
    ASSERT_FALSE(nnHas(r.messages, "*BOUNDARY_SPC_NODE 줄을 더하지 않은"));   // 함께 막은 자유도가 없다 — 문장대로 말 없음
}

TEST(NewNodeRefs_좌표계가_다르면_줄_없이_경고) {
    newnoderefs::Result r;
    const std::string d = "*KEYWORD\n*INITIAL_VELOCITY_NODE\n         1       1.0       0.0       0.0       0.0       0.0       0.0         5\n"
                          "         2       1.0       0.0       0.0\n*BOUNDARY_SPC_NODE\n         1         3         1\n         2         0         1\n*END\n";
    nnApply(nnLines(d), {nb(9, {1, 2}, "quad8")}, r);
    ASSERT_EQ((int)r.ivLines, 0);
    ASSERT_EQ((int)r.spcLines, 0);
    ASSERT_TRUE(nnHas(r.messages, "부모의 좌표계(ICID)가 다르다"));
    ASSERT_TRUE(nnHas(r.messages, "부모의 좌표계(CID)가 다르다"));
}

TEST(NewNodeRefs_하중_세트는_두고_경고_ADD_로_품은_세트도) {
    newnoderefs::Result r;
    const std::string d = "*KEYWORD\n*SET_NODE_LIST\n         5\n         1         2\n*SET_NODE_LIST\n         6\n         1         2\n"
                          "*SET_NODE_ADD\n         7\n         6\n*SET_NODE_LIST\n         8\n         1         2\n"
                          "*LOAD_NODE_SET\n         5         3         1       1.0\n         7         3         1       1.0\n*BOUNDARY_SPC_SET\n         5\n*END\n";
    const auto out = nnApply(nnLines(d), {nb(50, {1, 2}, "tet10")}, r);
    ASSERT_EQ((int)r.setMembers, 1);   // 세트 8 만
    ASSERT_TRUE(nnHas(r.messages, "[WARN] tet10: 절점 세트 SID 5 는 *LOAD_NODE_SET 이 쓴다 — 부모가 모두 든 새 절점 1 개를 넣지 않았다"));
    ASSERT_TRUE(nnHas(r.messages, "절점 세트 SID 6 는 *LOAD_NODE_SET 이 쓴다"));
    ASSERT_EQ(out[13], std::string("        50"));
}

TEST(NewNodeRefs_범위_꼴_COLUMN_GENERAL_인클루드_세트는_경고만) {
    newnoderefs::Result r;
    const std::string d = "*KEYWORD\n*SET_NODE_LIST_GENERATE\n         3\n         1        10\n*SET_NODE_COLUMN\n         4\n         1       1.0\n         2       1.0\n"
                          "*SET_NODE_GENERAL\n         5\nNODE               1         2\n*SET_NODE_GENERAL\n         6\nPART               1\n*END\n";
    const auto inc = nnLines("*SET_NODE_LIST\n         9\n         1         2\n");
    const auto out = nnApply(nnLines(d), {nb(50, {1, 2}, "refine")}, r, &inc);
    ASSERT_EQ((int)r.setMembers, 0);
    ASSERT_TRUE(nnHas(r.messages, "*SET_NODE_LIST_GENERATE SID 3(범위 꼴) — 부모가 모두 든 새 절점 1 개를 넣지 않았다"));
    ASSERT_TRUE(nnHas(r.messages, "*SET_NODE_COLUMN SID 4 — 부모가 모두 든 새 절점 1 개를 넣지 않았다"));
    ASSERT_TRUE(nnHas(r.messages, "*SET_NODE_GENERAL SID 5 — "));
    ASSERT_FALSE(nnHas(r.messages, "SID 6 —"));   // PART 꼴은 LS-DYNA 가 새 요소로 덮는다
    ASSERT_TRUE(nnHas(r.messages, "인클루드 bc.k 의 절점 세트 SID 9 — 부모가 모두 든 새 절점 1 개를 넣지 못했다"));
    // 범위가 새 번호까지 덮으면 이미 들었다 — 경고하지 않는다
    newnoderefs::Result r2;
    nnApply(nnLines("*KEYWORD\n*SET_NODE_LIST_GENERATE\n         3\n         1      9999\n*END\n"), {nb(50, {1, 2}, "refine")}, r2);
    ASSERT_EQ((int)r2.warnings, 0);
}

TEST(NewNodeRefs_새_절점이_다음_새_절점의_부모면_차례대로) {
    newnoderefs::Result r;
    // refine 이 101(1-2 가운데)을 짓고 뒤 hex20 이 201(101-2 가운데)을 지었다 — 세트 2 에 둘 다 · 201 의 속도는 101 과 2 의 평균
    const auto out = nnApply(nnLines(kNnDeck), {nb(101, {1, 2}, "refine"), nb(201, {2, 101}, "hex20")}, r);
    ASSERT_EQ(out[9], std::string("       101       201"));
    ASSERT_TRUE(nnHas(out, "       201       0.0       0.0   -1250.0"));
    ASSERT_TRUE(nnHas(r.messages, "refine: 부모 절점 규칙 — 새 절점 1 개"));
    ASSERT_TRUE(nnHas(r.messages, "hex20: 부모 절점 규칙 — 새 절점 1 개"));
}

TEST(NewNodeRefs_그_밖의_절점_줄_카드는_경고만) {
    newnoderefs::Result r;
    const std::string d = "*KEYWORD\n*LOAD_NODE_POINT\n         1         3         1       1.0\n         2         3         1       1.0\n"
                          "*DATABASE_HISTORY_NODE\n         1         2\n*BOUNDARY_SPC_NODE_ID\n         1SPC\n         1         0         1         1         1\n"
                          "         1SPC\n         2         0         1         1         1\n*END\n";
    nnApply(nnLines(d), {nb(50, {1, 2}, "split")}, r);
    ASSERT_TRUE(nnHas(r.messages, "[WARN] split: *LOAD_NODE_POINT 줄이 부모 모두에 있는 새 절점 1 개에는 줄을 더하지 않았다(그대로)"));
    ASSERT_TRUE(nnHas(r.messages, "*DATABASE_HISTORY_NODE 줄이 부모 모두에 있는"));
    ASSERT_TRUE(nnHas(r.messages, "*BOUNDARY_SPC_NODE_ID 줄이 부모 모두에 있는"));
    ASSERT_EQ((int)r.spcLines, 0);
}

TEST(NewNodeRefs_지운_절점은_넣지_않는다_실수_칸_꼴) {
    auto L = nnLines(kNnDeck);
    std::vector<newnoderefs::Source> src{{&L, true, "주 덱"}};
    const auto r = newnoderefs::expand(src, 8, {nb(101, {1, 2}, "hex20")}, [](int id) { return id != 101; });
    ASSERT_EQ((int)r.inserts.size(), 0);
    ASSERT_EQ(newnoderefs::realField(-1500.0, 10), std::string("   -1500.0"));
    ASSERT_EQ(newnoderefs::realField(0.25, 10), std::string("      0.25"));
    ASSERT_EQ(newnoderefs::realField(1.0 / 3.0, 10), std::string("0.33333333"));
    ASSERT_EQ(newnoderefs::realField(-1026.0 - 2.0 / 3.0, 10), std::string("-1026.6667"));
    ASSERT_EQ(newnoderefs::realField(1.5e-12, 10), std::string("   1.5e-12"));
    ASSERT_EQ(newnoderefs::realField(-0.0, 10), std::string("       0.0"));
}

TEST(NewNodeRefs_자리_가중_보간과_인클루드_줄은_주_덱_새_블록) {
    // 1/3 자리(부모 1 가중 2/3 · 부모 2 가중 1/3) — -2000 × 2/3 + -1000 × 1/3
    newnoderefs::Result r;
    const auto out = nnApply(nnLines(kNnDeck), {nb(101, {1, 2}, "refine", {2.0 / 3.0, 1.0 / 3.0})}, r);
    ASSERT_TRUE(nnHas(out, "       101       0.0       0.0-1666.6667"));
    // 부모의 IV · SPC 줄이 인클루드에만 있고 주 덱에 그 블록이 없으면 새 블록(결정 B2)
    auto L = nnLines("*KEYWORD\n*SET_NODE_LIST\n         1\n         1         2\n*END\n");
    const auto inc = nnLines("*INITIAL_VELOCITY_NODE\n         1       0.0       0.0   -1000.0\n         2       0.0       0.0   -3000.0\n"
                             "*BOUNDARY_SPC_NODE\n         1         0         1         1         1\n         2         0         1         1         0\n");
    std::vector<newnoderefs::Source> src{{&L, true, "주 덱"}, {&inc, false, "bc.k"}};
    const auto r2 = newnoderefs::expand(src, 8, {nb(9, {1, 2}, "hex20", {0.5, 0.5})}, nullptr);
    ASSERT_EQ((int)r2.newBlocks.size(), 2);
    ASSERT_EQ(r2.newBlocks[0].keyword, std::string("*INITIAL_VELOCITY_NODE"));
    ASSERT_EQ(r2.newBlocks[0].lines[0], std::string("         9       0.0       0.0   -2000.0       0.0       0.0       0.0         0"));
    ASSERT_EQ(r2.newBlocks[1].lines[0], std::string("         9         0         1         1         0         0         0         0"));
}

TEST(NewNodeRefs_이미_든_멤버와_줄은_다시_넣지_않는다) {
    // 같은 자리 옮기기(restack)가 새 절점 7 을 세트 · IV · SPC 에 이미 넣었다(결정 A2 「그대로」)
    newnoderefs::Result r;
    const std::string d = "*KEYWORD\n*SET_NODE_LIST\n         1\n         1         2         7\n*INITIAL_VELOCITY_NODE\n         1       1.0\n         2       1.0\n"
                          "         7       1.0\n*BOUNDARY_SPC_NODE\n         1         0         1\n         2         0         1\n         7         0         1\n*END\n";
    nnApply(nnLines(d), {nb(7, {1, 2}, "restack")}, r);
    ASSERT_EQ((int)r.setMembers, 0);
    ASSERT_EQ((int)r.ivLines, 0);
    ASSERT_EQ((int)r.spcLines, 0);
}

TEST(NewNodeRefs_원천_절점_참조_셈과_새_형상_경고) {
    auto L = nnLines(kNnDeck);
    std::vector<newnoderefs::Source> src{{&L, true, "주 덱"}};
    const auto r = newnoderefs::sourceRefs(src, 8, {2, 3});
    ASSERT_TRUE(r.sets.count(1) == 1 && r.sets.count(2) == 1);
    ASSERT_EQ((int)r.ivNodes, 1);
    ASSERT_EQ((int)r.spcNodes, 1);
    ASSERT_EQ(newnoderefs::describe(r), std::string("목록 세트(SID 1, 2) · *INITIAL_VELOCITY_NODE 줄(절점 1) · *BOUNDARY_SPC_NODE 줄(절점 1)"));
    ASSERT_TRUE(newnoderefs::newGeometryWarning("offset", 5, r).find("[WARN] offset: 새 형상의 새 절점 5 개는") != std::string::npos);
    ASSERT_TRUE(newnoderefs::newGeometryWarning("offset", 0, r).empty());
    ASSERT_TRUE(newnoderefs::newGeometryWarning("offset", 5, newnoderefs::sourceRefs(src, 8, {99})).empty());
}

// *NODE 의 TC · RC — 새 절점은 부모가 함께 막은 자유도만 받는다(2026-12-23). 코드 — 1 x · 2 y · 3 z · 4 xy · 5 yz · 6 zx · 7 xyz
TEST(NewNodeRefs_TC_RC_는_부모가_함께_막은_것) {
    const std::vector<newnoderefs::NodeDofs> d = {{0, 0}, {4, 7}, {6, 3}, {7, 5}, {3, 0}, {9, -1}};
    auto of = [&](int id) { return d[static_cast<size_t>(id)]; };
    auto is = [&](const std::vector<int>& p, int tc, int rc) { const auto r = newnoderefs::commonDofs(p, of); return r.tc == tc && r.rc == rc; };
    ASSERT_TRUE(is({1, 2}, 1, 3));      // xy ∩ zx = x · xyz ∩ z = z
    ASSERT_TRUE(is({1, 3}, 4, 5));      // xy ∩ xyz = xy · xyz ∩ yz = yz
    ASSERT_TRUE(is({2, 3}, 6, 3));      // zx ∩ xyz = zx · z ∩ yz = z
    ASSERT_TRUE(is({1, 4}, 0, 0));      // xy ∩ z = 없음
    ASSERT_TRUE(is({1, 2, 3, 0}, 0, 0));
    ASSERT_TRUE(is({3, 5}, 0, 0));      // 0-7 밖의 값은 막은 것으로 보지 않는다
    ASSERT_TRUE(is({}, 0, 0));
}
