// 모델링 레시피 덱 반쪽(commands/deck_recipe — DF-RL3) — 섹션 · 두께 · 재질 · 접촉(쪽 · 걸린 꼴) · 연결 낱말 열한 + other 를 작은 덱으로 잰다
#include "TestFramework.h"

#include "commands/deck_recipe.h"
#include "parser/KFileReader.h"

#include <filesystem>
#include <fstream>
#include <map>
#include <sstream>

namespace recipetest {

namespace fs = std::filesystem;

// 덱 줄 짓기 — 칸 폭대로
std::string i8(long long v) { std::ostringstream o; o.width(8); o << v; return o.str(); }
std::string i10(long long v) { std::ostringstream o; o.width(10); o << v; return o.str(); }
std::string f10(double v) { std::ostringstream o; o.width(10); o << v; return o.str(); }
std::string node(long long id, double x, double y, double z) {
    char b[80];
    std::snprintf(b, sizeof b, "%8lld%16.6f%16.6f%16.6f", id, x, y, z);
    return b;
}

// 판 둘(PID 1 · 2 — 셸) · 블록(3 — 솔리드) · 볼트 보(4) · 점용접 보(5) · 점착 솔리드(6) · *PART 없는 셸(7) · 솔리드 점용접(8 — 덩어리 둘)
std::string deck() {
    std::vector<std::string> L = {"*KEYWORD", "*NODE"};
    long long n = 1;
    // 판 1 절점 1-4(z 0) · 판 2 절점 5-8(z 1) · 블록 9-16 · 셸 7 은 17-20 · 점용접 솔리드 21-36
    const double q[4][2] = {{0, 0}, {1, 0}, {1, 1}, {0, 1}};
    for (int k = 0; k < 4; ++k) L.push_back(node(n++, q[k][0], q[k][1], 0));
    for (int k = 0; k < 4; ++k) L.push_back(node(n++, q[k][0], q[k][1], 1));
    for (int z = 0; z < 2; ++z)
        for (int k = 0; k < 4; ++k) L.push_back(node(n++, q[k][0] + 3, q[k][1], z));
    for (int k = 0; k < 4; ++k) L.push_back(node(n++, q[k][0] + 6, q[k][1], 0));
    for (int b = 0; b < 4; ++b)   // 점용접 솔리드 육면체 넷 — 둘씩 붙은 덩어리 둘
        for (int z = 0; z < 2; ++z)
            for (int k = 0; k < 4; ++k) L.push_back(node(n++, q[k][0] + 10 + (b / 2) * 5 + (b % 2), q[k][1], z));
    L.push_back("*ELEMENT_SHELL");
    L.push_back(i8(1) + i8(1) + i8(1) + i8(2) + i8(3) + i8(4));
    L.push_back(i8(2) + i8(2) + i8(5) + i8(6) + i8(7) + i8(8));
    L.push_back(i8(3) + i8(7) + i8(17) + i8(18) + i8(19) + i8(8));   // 절점 8 하나를 판 2 와 나눠 쓴다(세그먼트 300 의 주인은 아니다)
    L.push_back("*ELEMENT_SOLID");
    L.push_back(i8(10) + i8(3) + i8(9) + i8(10) + i8(11) + i8(12) + i8(13) + i8(14) + i8(15) + i8(16));
    // 점착 솔리드 — 판 1 절점 1-4 와 판 2 절점 5-8 사이(절점을 나눠 쓴다)
    L.push_back(i8(11) + i8(6) + i8(1) + i8(2) + i8(3) + i8(4) + i8(5) + i8(6) + i8(7) + i8(8));
    for (int b = 0; b < 4; ++b) {   // 점용접 솔리드 — b 0 · 1 은 절점 셋을 나눠 쓴 하나, 2 · 3 도 하나
        const long long base = 21 + 8 * b;
        long long ns[8];
        for (int k = 0; k < 8; ++k) ns[k] = base + k;
        if (b % 2 == 1) { ns[0] = base - 8 + 1; ns[3] = base - 8 + 2; ns[4] = base - 8 + 5; }   // 앞 육면체의 x+ 면 절점을 나눠 쓴다
        std::string l = i8(20 + b) + i8(8);
        for (long long v : ns) l += i8(v);
        L.push_back(l);
    }
    L.push_back("*ELEMENT_BEAM");
    L.push_back(i8(30) + i8(4) + i8(1) + i8(5) + i8(0));   // 볼트 — 두 끝이 CNRB 201 · 202
    L.push_back(i8(31) + i8(5) + i8(2) + i8(6) + i8(0));   // 점용접 보(ELFORM 9)
    L.push_back("*ELEMENT_MASS");
    L.push_back(i8(40) + i8(9) + "             1.0" + i8(0));
    L.push_back("*ELEMENT_MASS_PART");
    L.push_back(i8(2) + "             0.5" + "             0.0");
    auto part = [&](const char* t, int pid, int sec, int mid) { L.push_back("*PART"); L.push_back(t); L.push_back(i10(pid) + i10(sec) + i10(mid)); };
    part("PLATE_A", 1, 1, 1);
    part("PLATE_B", 2, 2, 2);
    part("BLOCK", 3, 3, 3);
    part("BOLT", 4, 4, 1);
    part("WELD", 5, 5, 5);
    part("GLUE", 6, 6, 3);
    part("NUGGET", 8, 3, 5);
    part("", 9, 1, 1);   // 빈 제목 줄도 카드다(제목을 비워 둘 수 있다) — 리더는 그 줄을 건너뛰어 이 파트를 잃는다
    L.push_back("*SECTION_SHELL");
    L.push_back(i10(1) + i10(2));
    L.push_back(f10(0.4) + f10(0.4) + f10(0) + f10(0));
    L.push_back("*SECTION_SHELL_TITLE");
    L.push_back("varying");
    L.push_back(i10(2) + i10(16));
    L.push_back(f10(0.5) + f10(0.6) + f10(0.5) + f10(0.5));
    L.push_back("*SECTION_SOLID");
    L.push_back(i10(3) + i10(1));
    L.push_back("*SECTION_BEAM");
    L.push_back(i10(4) + i10(1));
    L.push_back(f10(1) + f10(1));
    L.push_back("*SECTION_BEAM");
    L.push_back(i10(5) + i10(9));
    L.push_back(f10(1) + f10(1));
    L.push_back("*SECTION_SOLID");
    L.push_back(i10(6) + i10(20));
    L.push_back("*MAT_PIECEWISE_LINEAR_PLASTICITY_TITLE");
    L.push_back("steel");
    L.push_back(i10(1) + f10(7.85e-9) + f10(210000) + f10(0.3) + f10(300));
    L.push_back("");
    L.push_back("");
    L.push_back("");
    L.push_back("*MAT_024");
    L.push_back(i10(2) + f10(7.85e-9) + f10(210000) + f10(0.3) + f10(300));
    L.push_back("");
    L.push_back("");
    L.push_back("");
    L.push_back("*MAT_ELASTIC");
    L.push_back(i10(3) + f10(7.85e-9) + f10(210000) + f10(0.3));
    L.push_back("*MAT_SPOTWELD");
    L.push_back(i10(5) + f10(7.85e-9) + f10(210000) + f10(0.3) + f10(300));
    L.push_back("");
    L.push_back("*SET_PART_LIST");
    L.push_back(i10(100));
    L.push_back(i10(1) + i10(2));
    L.push_back("*SET_NODE_LIST");
    L.push_back(i10(200));
    L.push_back(i10(1) + i10(2) + i10(3) + i10(4));
    L.push_back("*SET_NODE_LIST");
    L.push_back(i10(201));
    L.push_back(i10(1) + i10(4));
    L.push_back("*SET_NODE_LIST");
    L.push_back(i10(202));
    L.push_back(i10(5) + i10(8));
    L.push_back("*SET_NODE_LIST");
    L.push_back(i10(203));
    L.push_back(i10(9) + i10(10));
    L.push_back("*SET_SEGMENT");   // 판 2 의 면 — 접촉 SURFB 를 세그먼트로
    L.push_back(i10(300));
    L.push_back(i10(5) + i10(6) + i10(7) + i10(8));
    L.push_back("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID");
    L.push_back(i10(11) + "plates to block");
    L.push_back(i10(100) + i10(3) + i10(2) + i10(3));
    L.push_back("");
    L.push_back("");
    L.push_back("*CONTACT_AUTOMATIC_SINGLE_SURFACE");
    L.push_back(i10(0) + i10(0) + i10(5) + i10(0));
    L.push_back("");
    L.push_back("");
    L.push_back("*CONTACT_TIED_SHELL_EDGE_TO_SURFACE");
    L.push_back(i10(200) + i10(300) + i10(4) + i10(0));
    L.push_back("");
    L.push_back("");
    L.push_back("*CONTACT_AUTOMATIC_GENERAL");   // 단일면 — SURFA 0 은 모든 파트(Vol_I *CONTACT SURFA · STYP 이 5 가 아니어도)
    L.push_back(i10(0) + i10(0) + i10(2) + i10(0));
    L.push_back("");
    L.push_back("");
    L.push_back("*CONSTRAINED_NODAL_RIGID_BODY");
    L.push_back(i10(0) + i10(0) + i10(201));
    L.push_back(i10(0) + i10(0) + i10(202));
    L.push_back(i10(0) + i10(0) + i10(203));
    L.push_back("*CONSTRAINED_SPOTWELD");
    L.push_back(i10(3) + i10(7));
    L.push_back("*CONSTRAINED_RIGID_BODIES");
    L.push_back(i10(3) + i10(6));
    L.push_back("*CONSTRAINED_JOINT_SPHERICAL_ID");
    L.push_back(i10(1));
    L.push_back(i10(9) + i10(13));
    L.push_back("*END");
    std::string s;
    for (const auto& l : L) s += l + "\n";
    return s;
}

const KooRemapper::recipe::PartDeck* row(const KooRemapper::recipe::DeckHalf& d, long long pid) {
    for (const auto& p : d.parts)
        if (p.pid == pid) return &p;
    return nullptr;
}

long long conn(const KooRemapper::recipe::PartDeck* p, const std::string& type) {
    if (!p) return -1;
    for (const auto& c : p->connections)
        if (c.type == type) return c.count;
    return 0;
}

KooRemapper::recipe::DeckHalf built(std::vector<std::string>& lines) {
    const fs::path path = fs::temp_directory_path() / "koorm_recipe_test.k";
    {
        std::ofstream f(path);
        f << deck();
    }
    KooRemapper::KFileReader r;
    const KooRemapper::Mesh m = r.readFile(path.string());
    lines.clear();
    std::ifstream f(path);
    for (std::string l; std::getline(f, l);) lines.push_back(l);
    fs::remove(path);
    // 섹션 묶음의 Card 1 줄 — 덱 쪽에선 조립기의 정본 셈(sectionDefinitionLines)이 준다. 이 덱은 키워드마다 카드 하나라 손으로 센다
    std::map<int, std::vector<size_t>> secDefs;
    for (size_t i = 0; i < lines.size(); ++i) {
        if (lines[i].rfind("*SECTION_", 0) != 0) continue;
        const size_t c1 = i + 1 + (lines[i].find("_TITLE") != std::string::npos ? 1 : 0);
        secDefs[std::stoi(lines[c1].substr(0, 10))].push_back(c1);
    }
    return KooRemapper::recipe::build(lines, m, secDefs);
}

}  // namespace recipetest

TEST(DeckRecipe_sectionThicknessMaterialAndNullWhy) {
    std::vector<std::string> lines;
    const auto d = recipetest::built(lines);
    const auto* p1 = recipetest::row(d, 1);
    const auto* p2 = recipetest::row(d, 2);
    const auto* p3 = recipetest::row(d, 3);
    const auto* p7 = recipetest::row(d, 7);
    ASSERT_TRUE(p1 && p2 && p3 && p7);
    ASSERT_EQ(p1->title, std::string("PLATE_A"));
    ASSERT_EQ(p1->section, std::string("shell"));
    ASSERT_TRUE(p1->hasT);
    ASSERT_NEAR(p1->t, 0.4, 1e-12);                                  // T3 · T4 의 0 은 T1(Vol_I *SECTION_SHELL)
    ASSERT_EQ(p1->mat, std::string("MAT_PIECEWISE_LINEAR_PLASTICITY"));   // 적힌 그대로 — `*` · `_TITLE` 만 뗀다
    ASSERT_EQ(p2->mat, std::string("MAT_024"));
    ASSERT_FALSE(p2->hasT);
    ASSERT_EQ(p2->nullWhy.at("t_mm"), std::string("varying_thickness"));
    ASSERT_EQ(p3->section, std::string("solid"));
    ASSERT_EQ(p3->nullWhy.at("t_mm"), std::string("not_shell"));
    ASSERT_EQ(p7->nullWhy.at("secid"), std::string("no_part_card"));   // 요소만 있고 *PART 가 없다
    ASSERT_EQ(recipetest::row(d, 4)->section, std::string("beam"));
    const auto* p9 = recipetest::row(d, 9);
    ASSERT_TRUE(p9 && p9->hasSecid && p9->secid == 1 && p9->mid == 1 && p9->title.empty() && p9->hasT);
}

TEST(DeckRecipe_contactsSideViaSet) {
    std::vector<std::string> lines;
    const auto d = recipetest::built(lines);
    auto has = [](const KooRemapper::recipe::PartDeck* p, long long id, const char* side, const char* via, long long set) {
        for (const auto& c : p->contacts)
            if (c.id == id && c.side == side && c.via == via && (set < 0 ? !c.hasSet : (c.hasSet && c.set == set))) return true;
        return false;
    };
    const auto* p1 = recipetest::row(d, 1);
    const auto* p2 = recipetest::row(d, 2);
    const auto* p3 = recipetest::row(d, 3);
    ASSERT_TRUE(has(p1, 11, "slave", "part_set", 100));                 // `_ID` 의 CID
    ASSERT_TRUE(has(p3, 11, "master", "part", -1));
    ASSERT_TRUE(has(p1, 12, "slave", "all", -1));                        // CID 없음 — 가장 큰 CID(11) 뒤 차례 1 → 12(검토 D15) · 단일면 · STYP 5
    ASSERT_TRUE(has(p1, 13, "slave", "node_set", 200));                  // 절점 세트 → 그 절점을 쓰는 PID
    ASSERT_TRUE(has(p2, 13, "master", "segment_set", 300));
    ASSERT_FALSE(has(p3, 13, "slave", "node_set", 200));
    ASSERT_TRUE(has(p3, 14, "slave", "all", -1));                        // 단일면의 SURFA 0
    ASSERT_FALSE(has(recipetest::row(d, 7), 13, "master", "segment_set", 300));   // 절점 하나만 나눠 쓴 셸은 그 세그먼트의 주인이 아니다
    // 격자 밖 요소(볼트 보 4 · 용접 보 5)는 절점 · 세그먼트 세트의 주인이 아니다(그 절점을 써도)
    ASSERT_FALSE(has(recipetest::row(d, 4), 13, "slave", "node_set", 200));
    ASSERT_FALSE(has(recipetest::row(d, 5), 13, "master", "segment_set", 300));
    for (const auto& c : p1->contacts) ASSERT_TRUE(c.type.find("_ID") == std::string::npos);
}

TEST(DeckRecipe_connectionWordsByKeywordFamily) {
    std::vector<std::string> lines;
    const auto d = recipetest::built(lines);
    const auto* p1 = recipetest::row(d, 1);
    const auto* p2 = recipetest::row(d, 2);
    const auto* p3 = recipetest::row(d, 3);
    ASSERT_EQ(recipetest::conn(recipetest::row(d, 4), "bolt_beam_cnrb"), 1);   // 보 두 끝이 CNRB 둘
    ASSERT_EQ(recipetest::conn(p1, "bolt_beam_cnrb"), 1);
    ASSERT_EQ(recipetest::conn(p2, "bolt_beam_cnrb"), 1);
    ASSERT_EQ(recipetest::conn(p1, "cnrb"), 0);                                // 볼트의 CNRB 는 cnrb 로 세지 않는다
    ASSERT_EQ(recipetest::conn(p3, "cnrb"), 1);                                // 홀로 선 CNRB 203
    ASSERT_EQ(recipetest::conn(recipetest::row(d, 5), "spotweld_beam"), 1);    // 보 ELFORM 9
    ASSERT_EQ(recipetest::conn(recipetest::row(d, 8), "spotweld_solid"), 2);   // 재질 *MAT_SPOTWELD 솔리드 넷 = 덩어리 둘
    ASSERT_EQ(recipetest::conn(p1, "spotweld_constraint"), 1);                 // *CONSTRAINED_SPOTWELD 3 · 7
    ASSERT_EQ(recipetest::conn(p2, "spotweld_constraint"), 1);
    ASSERT_EQ(recipetest::conn(p3, "rigid_merge"), 1);
    ASSERT_EQ(recipetest::conn(recipetest::row(d, 6), "rigid_merge"), 1);
    ASSERT_EQ(recipetest::conn(p3, "mass"), 1);                                // *ELEMENT_MASS 절점 9
    ASSERT_EQ(recipetest::conn(p2, "mass"), 1);                                // *ELEMENT_MASS_PART 2
    ASSERT_EQ(recipetest::conn(recipetest::row(d, 6), "adhesive"), 1);         // 점착 솔리드 하나
    ASSERT_EQ(recipetest::conn(p1, "adhesive"), 1);                            // 그 요소와 절점을 나눠 쓴 판 둘
    ASSERT_EQ(recipetest::conn(p2, "adhesive"), 1);
    ASSERT_EQ(recipetest::conn(p1, "tie"), 1);                                 // *CONTACT_TIED_* 의 두 면
    ASSERT_EQ(recipetest::conn(p2, "tie"), 1);
    // 옵션이 붙은 관절(_ID)은 PID 로 나누지 않고 unresolved 에 싣는다(지어내지 않는다)
    bool joint = false;
    for (const auto& u : d.unresolved) joint = joint || (u.what == "connection" && u.keyword == "*CONSTRAINED_JOINT_SPHERICAL_ID");
    ASSERT_TRUE(joint);
    const std::string js = KooRemapper::recipe::toJson(d, std::string(64, 'a'), "dynaforge@test");
    ASSERT_TRUE(js.find("\"format\": \"hwax-modeling-recipe\"") != std::string::npos);
    ASSERT_TRUE(js.find("\"origin\": \"machine\"") != std::string::npos);
    ASSERT_TRUE(js.find("\"from\": \"own_deck\"") != std::string::npos);
}
