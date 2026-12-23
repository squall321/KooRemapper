// 쪼갠 요소의 면을 적은 세그먼트 → 자식 면(assembly/RefineSegments) — 줄 고침 · 딸린 값 보간 · 못 나누는 꼴 · 인클루드 세기 · 글
#include "TestFramework.h"

#include "assembly/RefineSegments.h"
#include "parser/NodeRefs.h"

#include <algorithm>
#include <string>
#include <vector>

namespace rs = KooRemapper::refinesegs;
using KooRemapper::Element;
using KooRemapper::ElementType;
using KooRemapper::Mesh;

namespace refinesegstest {

// 새 절점의 번호를 부른 인자로 짓는다 — 모서리 1000 + 100·작은쪽 + 10·큰쪽 + (작은쪽에서 몇째) · 사각 면 안 9000 + 10i + j · 삼각 면 8000
rs::NewNodes named() {
    rs::NewNodes n;
    n.edge = [](int a, int b, int k, int m) { return 1000 + 100 * std::min(a, b) + 10 * std::max(a, b) + (a < b ? k : m - k); };
    n.quad = [](const std::array<int, 4>&, int i, int j, int) { return 9000 + 10 * i + j; };
    n.tri = [](int, int, int) { return 8000; };
    return n;
}
Mesh cube() {
    Mesh m;
    Element e(1, 1, {1, 2, 3, 4, 5, 6, 7, 8});
    e.type = ElementType::HEX8;
    m.elements[1] = e;
    return m;
}
std::string row(std::initializer_list<int> v) {
    std::string s;
    for (int x : v) { const std::string t = std::to_string(x); s += std::string(10 - t.size(), ' ') + t; }
    return s;
}
using Lines = std::vector<std::string>;
struct Out { std::vector<rs::Edit> edits; rs::Report rep; };
Out run(const Lines& L, rs::Cut c, bool editable = true) {
    Out o;
    const Mesh m = cube();
    o.edits = rs::split({{&L, editable, "f.k"}}, 8, m, {c}, named(), o.rep);
    return o;
}

}  // namespace refinesegstest
using namespace refinesegstest;

TEST(RefineSegments_사각면_1대2_고리차례와_딸린칸) {
    const Lines L = {"*SET_SEGMENT", row({7}), row({6, 7, 8, 5}) + "       2.5"};
    const auto o = run(L, {1, 2, false});
    ASSERT_TRUE(o.edits.size() == 1 && o.edits[0].replace.size() == 1 && o.edits[0].insertAfter.size() == 1);
    Lines all = {o.edits[0].replace.at(2)};
    for (const auto& r : o.edits[0].insertAfter.at(2)) all.push_back(r);
    ASSERT_TRUE(all == (Lines{row({6, 1671, 9011, 1561}) + "       2.5", row({1671, 7, 1781, 9011}) + "       2.5",
                              row({1561, 9011, 1581, 5}) + "       2.5", row({9011, 1781, 8, 1581}) + "       2.5"}));
    ASSERT_TRUE(o.rep.done.size() == 1 && o.rep.done[0].first == "*SET_SEGMENT 7" && o.rep.done[0].second == (std::pair<size_t, size_t>{1, 4}) && o.rep.sets.count(7));
    ASSERT_TRUE(o.rep.messages().size() == 1 && o.rep.messages()[0].find("1 개를 자식 면 4 개로") != std::string::npos);
}

TEST(RefineSegments_응집의_옆면은_한쪽으로만) {
    const Lines L = {"*SET_SEGMENT", row({7}), row({1, 2, 6, 5}), row({6, 5, 1, 2}), row({1, 2, 3, 4})};
    const auto o = run(L, {1, 3, true});
    ASSERT_TRUE(o.edits[0].insertAfter.at(2).size() == 2 && o.edits[0].insertAfter.at(3).size() == 2 && o.edits[0].insertAfter.at(4).size() == 8);
    ASSERT_TRUE(o.edits[0].replace.at(2) == row({1, 1121, 1561, 5}) && o.edits[0].insertAfter.at(2).back() == row({1122, 2, 6, 1562}));
    ASSERT_TRUE(o.edits[0].replace.at(3) == row({6, 1562, 1122, 2}));   // 두께 방향 변이 N2 → N3 이어도
}

// 응집 요소의 옆면이 쪼갠 솔리드의 면이기도 하면 어느 쪽을 먼저 쪼갰든 다 나뉜 솔리드 쪽이다
TEST(RefineSegments_응집과_솔리드가_나눠_쓰는_면) {
    Mesh m = cube();
    Element e(2, 2, {2, 9, 10, 3, 6, 11, 12, 7});
    e.type = ElementType::HEX8;
    m.elements[2] = e;
    const Lines L = {"*SET_SEGMENT", row({7}), row({2, 3, 7, 6})};
    for (const std::vector<rs::Cut>& cuts : {std::vector<rs::Cut>{{1, 2, true}, {2, 2, false}}, std::vector<rs::Cut>{{2, 2, false}, {1, 2, true}}}) {
        rs::Report rep;
        const auto ed = rs::split({{&L, true, "f.k"}}, 8, m, cuts, named(), rep);
        ASSERT_TRUE(ed[0].insertAfter.at(2).size() == 3 && rep.done[0].second.second == 4);
    }
}

TEST(RefineSegments_NONUNIFORM_압력_보간) {
    const Lines L = {"*LOAD_SEGMENT_NONUNIFORM", row({3}), row({5, 6, 7, 8}), "       1.0       2.0       4.0       3.0"};
    const auto o = run(L, {1, 2, false});
    ASSERT_TRUE(o.edits[0].replace.size() == 3 && o.edits[0].insertAfter.at(3).size() == 9);
    const auto cells = [](const std::string& s) { std::vector<double> v; for (size_t k = 0; k < 4; ++k) v.push_back(std::stod(s.substr(10 * k, 10))); return v; };
    ASSERT_TRUE(cells(o.edits[0].replace.at(3)) == (std::vector<double>{1.0, 1.5, 2.5, 2.0}));
    ASSERT_TRUE(cells(o.edits[0].insertAfter.at(3)[8]) == (std::vector<double>{2.5, 3.0, 4.0, 3.5}));
    ASSERT_TRUE(o.edits[0].insertAfter.at(3)[0] == L[1]);
}

TEST(RefineSegments_못_나누는_꼴과_남의_면) {
    const Lines L = {"*SET_SEGMENT", row({7}), row({1, 2, 7, 8}), row({11, 12, 13, 14}), row({1, 2, 12, 11})};
    const auto o = run(L, {1, 2, false});
    ASSERT_TRUE(o.edits[0].replace.empty() && o.rep.kept.size() == 1 && o.rep.keptFirst == "*SET_SEGMENT 7 절점 1-2-7-8");
    const Lines X = {"*SET_SEGMENT", row({7}), row({5, 7, 6, 8})};   // 요소의 면이지만 고리가 꼬였다
    const auto x = run(X, {1, 2, false});
    ASSERT_TRUE(x.edits[0].replace.empty() && x.rep.kept.size() == 1);
    const Lines P = {"*LOAD_SEGMENT_NONUNIFORM", row({3}), row({5, 6, 7, 8}), "       &pa       2.0       4.0       3.0"};
    ASSERT_TRUE(run(P, {1, 2, false}).rep.kept.size() == 1);
    const Lines G = {"*SET_SEGMENT_GENERAL", row({7}), "PSLDF3    " + row({1})};
    ASSERT_TRUE(run(G, {1, 2, false}).rep.byNumber.size() == 1);
    const Lines H = {"*SET_SEGMENT_GENERAL", row({7}), "PSLDF3    " + row({2})};   // 쪼개지 않은 파트
    ASSERT_TRUE(run(H, {1, 2, false}).rep.byNumber.empty());
}

TEST(RefineSegments_인클루드는_세기만) {
    const Lines L = {"*SET_SEGMENT", row({7}), row({5, 6, 7, 8}), row({1, 2, 6, 5}), row({11, 12, 13, 14})};
    const auto o = run(L, {1, 2, false}, false);
    ASSERT_TRUE(o.edits[0].replace.empty() && o.edits[0].insertAfter.empty() && o.rep.left.at("f.k").size() == 2 && o.rep.done.empty());
}

TEST(NodeRefs_faces_줄묶음과_DSEG) {
    const Lines L = {"*SET_SEGMENT_GENERAL", row({7}), "SEG       " + row({1, 2, 3, 4}), "DSEG      " + row({5, 6, 7, 8}), "*LOAD_SEGMENT", row({3, 1, 0, 1, 2, 3, 4}),
                     "*LOAD_SEGMENT_NONUNIFORM", row({3}), row({5, 6, 7, 8}), "       1.0       2.0       4.0       3.0"};
    const auto plain = KooRemapper::noderefs::faces(L, 8);
    const auto all = KooRemapper::noderefs::faces(L, 8, true);
    ASSERT_TRUE(plain.faces.size() == 3 && all.faces.size() == 4);
    std::vector<std::vector<size_t>> rows;
    for (const auto& f : all.faces) rows.push_back(f.rows);
    std::sort(rows.begin(), rows.end());
    ASSERT_TRUE(rows == (std::vector<std::vector<size_t>>{{2}, {3}, {5}, {7, 8, 9}}));
}
