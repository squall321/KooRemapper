// 솔버 내보내기(src/export) — 대장의 규칙 찾기 · 약속 지키기 · 번호 매기기 · 이름 짓기 · 세그먼트 면 찾기 · 규칙표가 갖출 것
#include "TestFramework.h"

#include "export/ExportTarget.h"

#include <cstring>
#include <set>

namespace exporttest {

using namespace KooRemapper::solver_export;

Block block(const std::string& kw, size_t items = 0) {
    Block b;
    b.keyword = kw;
    b.items = items;
    return b;
}

TEST(SolverExport_Ledger_RuleChoice) {
    static const Rule rows[] = {{"*MAT_ELASTIC", Cls::Exact, "", "t"}, {"*MAT_*", Cls::Ignored, "대상 규칙", "t"}, {"*MAT_ELASTIC_PLASTIC*", Cls::Approx, "w", "t"},
                                {"*SET_NODE*", Cls::Ignored, "머리", "t"}, {"*SET_NODE", Cls::Exact, "", "t"}};
    const RuleTable t{rows, 5};
    const std::vector<Block> b = {block("*MAT_ELASTIC"), block("*MAT_ELASTIC_TITLE"), block("*MAT_NULL"), block("*MAT_ELASTIC_PLASTIC_THERMAL"),
                                  block("*DATABASE_GLSTAT"), block("*NO_SUCH_CARD"), block("*MAT_ELASTIC_FLUID"), block("*SET_NODE")};
    Ledger led(b, t, {});
    const auto& e = led.entries();
    ASSERT_TRUE(e[0].cls == Cls::Exact);
    ASSERT_TRUE(e[1].cls == Cls::Exact);                                        // _TITLE 은 뗀 이름으로 찾는다
    ASSERT_TRUE(e[2].cls == Cls::Ignored && e[2].why.front() == "대상 규칙");   // 같은 길이면 공용 표(*MAT_* 못 옮김)보다 대상이 이긴다
    ASSERT_TRUE(e[3].cls == Cls::Approx);                                       // 가장 긴 머리 맞춤
    ASSERT_TRUE(e[4].cls == Cls::Ignored);                                      // 대상이 말하지 않은 것은 공용 표
    ASSERT_TRUE(e[5].cls == Cls::Dropped && !e[5].inTable && !e[5].why.empty());
    ASSERT_TRUE(e[6].cls == Cls::Ignored);                                      // 통째 규칙은 더 긴 이름에 맞지 않는다
    ASSERT_TRUE(e[7].cls == Cls::Exact);                                        // 같은 글이면 통째 맞춤이 머리 맞춤을 이긴다
    ASSERT_EQ(led.outsideTable(), static_cast<size_t>(1));
}

TEST(SolverExport_Ledger_PromiseKept) {
    static const Rule rows[] = {{"*A", Cls::Exact, "", "t"}, {"*B", Cls::Approx, "달라진다", "t"}, {"*C", Cls::Ignored, "뜻 없음", "t"}};
    const std::vector<Block> b = {block("*A", 3), block("*A", 3), block("*B"), block("*B"), block("*C"), block("*A", 3)};
    Ledger led(b, RuleTable{rows, 3}, {{5, Cls::Approx, "읽는 쪽의 말"}});
    led.wrote(0, 3);
    led.wrote(1, 2);
    led.wrote(3);
    led.wrote(5, 3);
    led.mark(5, Cls::Exact, "더 나은 판정은 분류를 되돌리지 않는다");
    led.close();
    const auto& e = led.entries();
    ASSERT_TRUE(e[0].cls == Cls::Exact);
    ASSERT_TRUE(e[1].cls == Cls::Dropped);      // 3 가운데 2 만
    ASSERT_TRUE(e[2].cls == Cls::Dropped);      // 약속만 하고 옮기지 않았다
    ASSERT_TRUE(e[3].cls == Cls::Approx);
    ASSERT_TRUE(e[4].cls == Cls::Ignored);      // 뜻 없는 카드는 옮길 것이 없다
    ASSERT_TRUE(e[5].cls == Cls::Approx);
    ASSERT_TRUE(!led.lossless());
    ASSERT_EQ(led.count(Cls::Dropped), static_cast<size_t>(2));
}

TEST(SolverExport_RuleTables_Complete) {
    std::vector<const RuleTable*> tables = {&commonRules()};
    for (const Target* t : targets()) if (t->rules.size) tables.push_back(&t->rules);
    ASSERT_TRUE(tables.size() >= 4);
    for (const RuleTable* t : tables) {
        std::set<std::string> keys;
        for (size_t i = 0; i < t->size; ++i) {
            const Rule& r = t->rows[i];
            ASSERT_TRUE(keys.insert(r.key).second);                             // 같은 열쇠가 두 번이면 뒤 줄은 죽은 줄이다
            ASSERT_TRUE(r.key[0] == '*' && std::strlen(r.key) > 1);
            ASSERT_TRUE(r.source && *r.source);                                 // 출처 없는 줄은 결함이다
            ASSERT_TRUE(r.cls == Cls::Exact || (r.why && *r.why));              // 그대로가 아니면 까닭을 말한다
        }
    }
    std::set<std::string> names;
    for (const Target* t : targets()) {
        ASSERT_TRUE(names.insert(t->name).second);
        for (const char* p = t->checked; *p && t->make; ++p) ASSERT_TRUE(static_cast<unsigned char>(*p) < 0x80);   // 파일 머리에 나간다(7 비트)
    }
    ASSERT_TRUE(findTarget("abaqus") && findTarget("ansys") && findTarget("gmsh") && findTarget("openradioss") && !findTarget("Abaqus"));
}

TEST(SolverExport_Names) {
    ASSERT_EQ(safeName("P", 12, "battery top (old).k", 80), std::string("P12_battery_top_old_k"));
    ASSERT_EQ(safeName("P", 12, "", 80), std::string("P12"));
    ASSERT_EQ(safeName("P", 12, "\xEB\xB0\xB0\xED\x84\xB0\xEB\xA6\xAC", 80), std::string("P12"));
    ASSERT_EQ(safeName("P", 1234567890, "abcdefgh", 14), std::string("P1234567890_ab"));
    ASSERT_EQ(safeName("P", 1, "a__b", 4), std::string("P1_a"));                // 끝에 밑줄을 남기지 않는다
    Set s;
    s.kind = Set::Kind::Segment;
    s.id = 5;
    ASSERT_EQ(setName(s, 32), std::string("SEG5"));
}

TEST(SolverExport_Real_RoundTrip) {
    for (double v : {0.1, -1.0 / 3.0, 1e-300, 123456789.125, 3.0, 0.0, -2.5e21}) {
        size_t used = 0;
        ASSERT_TRUE(std::stod(real(v), &used) == v && used == real(v).size() && real(v).find('e') == std::string::npos);   // 지수는 E(Abaqus UG 1.2.1)
        ASSERT_TRUE(real(v).find_first_of(".E") != std::string::npos);          // 정수로 보이지 않는다
    }
    for (double v : {-1.2345678901234567e-5, 9.8765432109876543e-300, -0.0012345678901234567}) {   // 20 글자를 넘으면 자릿수를 줄인다(지수는 남는다)
        ASSERT_TRUE(real(v).size() <= 20);
        ASSERT_NEAR(std::stod(real(v)) / v, 1.0, 1e-11);
    }
}

Model twoFamilies() {
    Model m;
    m.deck.blocks = {block("*NODE", 9), block("*ELEMENT_SOLID", 2), block("*ELEMENT_SHELL", 2)};
    const double q[8][3] = {{0, 0, 0}, {1, 0, 0}, {1, 1, 0}, {0, 1, 0}, {0, 0, 1}, {1, 0, 1}, {1, 1, 1}, {0, 1, 1}};
    for (int i = 0; i < 8; ++i) m.nodes.push_back({10 + i, q[i][0], q[i][1], q[i][2]});
    m.nodes.push_back({2000000000, 5, 5, 5});
    auto add = [&](int id, Family f, Shape s, std::vector<int> c, int blk) {
        Elem e;
        e.id = id;
        e.pid = 1;
        e.family = f;
        e.shape = s;
        e.n = static_cast<uint8_t>(c.size());
        e.first = static_cast<uint32_t>(m.conn.size());
        e.block = blk;
        m.conn.insert(m.conn.end(), c.begin(), c.end());
        m.elems.push_back(e);
    };
    add(7, Family::Solid, Shape::Hex8, {10, 11, 12, 13, 14, 15, 16, 17}, 1);
    add(999, Family::Solid, Shape::Tet4, {10, 11, 13, 14}, 1);
    add(7, Family::Shell, Shape::Quad4, {14, 15, 16, 17}, 2);
    add(8, Family::Shell, Shape::Tri3, {10, 11, 15}, 2);
    return m;
}

TEST(SolverExport_Numbering) {
    const Model m = twoFamilies();
    Ledger led(m.deck.blocks, RuleTable{}, {});
    std::string why;
    Numbering n = numberFor(m, 2147483647, led, why);
    ASSERT_TRUE(why.empty() && n.nodesChanged == 0 && n.node.back() == 2000000000);
    ASSERT_TRUE(n.elem == std::vector<int>({7, 999, 1000, 8}));                 // 앞 족의 번호는 그대로 · 겹친 셸만 새 번호
    ASSERT_EQ(n.elemsChanged, static_cast<size_t>(1));
    ASSERT_EQ(n.nextElem, 1001LL);
    ASSERT_EQ(renumberJson(m, n), std::string("{\"nodes\": [], \"elements\": [[\"shell\", 7, 1000]]}"));
    n = numberFor(m, 999, led, why);                                            // 상한 999 — 절점은 다시 매기고, 겹친 요소는 빈 번호를 아래에서 찾는다
    ASSERT_TRUE(why.empty() && n.nodesChanged == 9 && n.node.back() == 9);
    ASSERT_TRUE(n.elem == std::vector<int>({7, 999, 1, 8}));
    ASSERT_EQ(renumberJson(m, n), std::string("{\"nodes\": [[10, 1, 8], [2000000000, 9, 1]], \"elements\": [[\"shell\", 7, 1]]}"));
    ASSERT_EQ(n.nodeOf(m, 2000000000), 9);
    ASSERT_EQ(n.nodeOf(m, 5), 0);
    numberFor(m, 3, led, why);
    ASSERT_TRUE(!why.empty());                                                  // 담을 수 없으면 까닭
}

TEST(SolverExport_SegmentFaces) {
    Model m = twoFamilies();
    Set s;
    s.kind = Set::Kind::Segment;
    s.segments = {{{10, 13, 12, 11}}, {{14, 15, 16, 17}}, {{17, 16, 15, 14}}, {{10, 11, 15, 15}}, {{15, 11, 10, 10}}, {{10, 11, 12, 13}}, {{10, 11, 16, 17}}, {{10, 11, 14, 14}}};
    m.sets.push_back(s);
    const auto h = segmentFaces(m, {0})[0];
    ASSERT_TRUE(h[0].elem == 0 && h[0].face == 0 && !h[0].shared);              // 바닥(바깥 감김)
    ASSERT_TRUE(h[1].elem == 0 && h[1].face == 1 && h[1].shared);               // 위 — 셸과 겹쳤다 · 솔리드를 고른다
    ASSERT_TRUE(h[2].elem == 0 && h[2].face == 1);                              // 감김이 반대여도 그 면이다
    ASSERT_TRUE(h[3].elem == 3 && h[3].face == 0);                              // 셸 — 같은 감김이면 양의 쪽
    ASSERT_TRUE(h[4].elem == 3 && h[4].face == 1);
    ASSERT_TRUE(h[5].elem == 0 && h[5].face == 0);
    std::swap(m.elems[0], m.elems[2]);                                          // 셸이 먼저 온 덱에서도 솔리드를 고른다(감김이 반대인 세그먼트까지)
    const auto r = segmentFaces(m, {0})[0];
    ASSERT_TRUE(r[1].elem == 2 && r[1].face == 1 && r[1].shared && r[2].elem == 2 && r[2].shared);
    ASSERT_TRUE(h[6].elem == -1);                                               // 대각 — 어느 면도 아니다
    ASSERT_TRUE(h[7].elem == 1 && shapeFaces(Shape::Tet4)[static_cast<size_t>(h[7].face)] == std::vector<int>({0, 1, 3}));
}

}  // namespace exporttest
