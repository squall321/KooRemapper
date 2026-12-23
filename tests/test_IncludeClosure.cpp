// 인클루드 닫힘 리더 — 매뉴얼 규칙을 하나씩 못 박는다(규칙과 근거는 IncludeClosure.h)
//
// 왜 이 파일이 있나 (2026-10-15).
//
//   인클루드를 따라가는 구현이 넷이었고 서로 달랐다. 정본을 하나 세웠으니 **그 정본이 매뉴얼과
//   같은지**를 여기서 직접 본다. 특히 두 자리는 다른 구현들이 실제로 달랐던 곳이라 일부러
//   갈리는 꼴로 고정한다 — ① 중첩 인클루드를 **주 덱 폴더**에서 찾는다(`cleanup_nodes` 는 포함하는
//   파일의 폴더로 풀었다) ② 맨 `*INCLUDE` 가 아닌 카드는 **따라가지 않고 말한다**(`modelmeta` 는
//   `_TRANSFORM` 을 오프셋 없이 읽고 `_PATH` 의 디렉터리를 파일로 열었다).
#include "TestFramework.h"

#include "parser/IncludeClosure.h"
#include "parser/ElementCardLayout.h"   // scalarNodeMaxIdFile — 스칼라 절점 번호(셋째 묶음)

#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

using namespace KooRemapper;

namespace {

namespace fs = std::filesystem;

// 시험마다 빈 폴더 하나. 이름에 시험 이름을 넣어 겹치지 않게 한다.
struct Scratch {
    fs::path root;
    explicit Scratch(const std::string& tag) {
        root = fs::temp_directory_path() / ("koorm_incl_" + tag);
        std::error_code ec;
        fs::remove_all(root, ec);
        fs::create_directories(root);
    }
    ~Scratch() { std::error_code ec; fs::remove_all(root, ec); }
    std::string put(const std::string& rel, const std::string& body) const {
        const fs::path p = root / rel;
        fs::create_directories(p.parent_path());
        std::ofstream(p) << body;
        return p.string();
    }
};

std::vector<std::string> splitLines(const std::string& body) {
    std::vector<std::string> out;
    size_t a = 0;
    while (a <= body.size()) {
        size_t b = body.find('\n', a);
        if (b == std::string::npos) { if (a < body.size()) out.push_back(body.substr(a)); break; }
        out.push_back(body.substr(a, b - a));
        a = b + 1;
    }
    return out;
}

include_closure::Closure readMain(const Scratch& s, const std::string& rel, const std::string& body) {
    const std::string p = s.put(rel, body);
    return include_closure::read(p, splitLines(body));
}

std::string baseOf(const std::string& p) { return fs::path(p).filename().string(); }

}  // namespace

// ── 이름 카드 ───────────────────────────────────────────────────────────────

TEST(IncludeClosure_한_카드에_이름_여러_장) {
    // Vol_I 179253 — "Include as many of this card as needed. The next keyword card terminates".
    Scratch s("multi");
    s.put("a.k", "*KEYWORD\n*END\n");
    s.put("b.k", "*KEYWORD\n*END\n");
    auto c = readMain(s, "main.k", "*KEYWORD\n*INCLUDE\na.k\n$ 주석\n\nb.k\n*END\n");
    ASSERT_EQ(c.files.size(), (size_t)2);
    ASSERT_EQ(baseOf(c.files[0].path), std::string("a.k"));
    ASSERT_EQ(baseOf(c.files[1].path), std::string("b.k"));
    ASSERT_EQ(c.cards, (size_t)2);
    ASSERT_TRUE(c.complete());
}

TEST(IncludeClosure_이름_이음_스페이스_플러스) {
    // Vol_I 179670 — 앞줄을 "␣+" 로 끝내면 다음 줄이 이어진다.
    std::vector<std::string> l = {"*INCLUDE", "very/long/fold +", "er/name.k", "*END"};
    auto n = include_closure::namesFrom(l, 1);
    ASSERT_EQ(n.size(), (size_t)1);
    ASSERT_EQ(n[0].name, std::string("very/long/folder/name.k"));
    ASSERT_EQ(n[0].line, (size_t)1);
    // 세 줄이 상한이다 — 넷째 줄은 새 이름이다.
    std::vector<std::string> l3 = {"*INCLUDE", "a +", "b +", "c +", "d.k"};
    auto n3 = include_closure::namesFrom(l3, 1);
    ASSERT_EQ(n3.size(), (size_t)2);
    ASSERT_EQ(n3[0].name, std::string("abc +"));
    ASSERT_EQ(n3[1].name, std::string("d.k"));
}

// ── 중첩 · *END · 순환 ──────────────────────────────────────────────────────

TEST(IncludeClosure_중첩은_깊이_우선_차례) {
    Scratch s("nest");
    s.put("a.k", "*KEYWORD\n*INCLUDE\nb.k\n*SET_PART\n1\n*END\n");
    s.put("b.k", "*KEYWORD\n*END\n");
    s.put("c.k", "*KEYWORD\n*END\n");
    auto c = readMain(s, "main.k", "*KEYWORD\n*INCLUDE\na.k\nc.k\n*END\n");
    ASSERT_EQ(c.files.size(), (size_t)3);
    ASSERT_EQ(baseOf(c.files[0].path), std::string("a.k"));
    ASSERT_EQ(baseOf(c.files[1].path), std::string("b.k"));   // a 안의 b 가 c 보다 먼저다
    ASSERT_EQ(baseOf(c.files[2].path), std::string("c.k"));
    ASSERT_EQ(c.files[1].depth, (size_t)2);
    ASSERT_EQ(baseOf(c.files[1].from), std::string("a.k"));
}

TEST(IncludeClosure_인클루드_파일의_END_는_그_파일만_끝낸다) {
    // Vol_I 179654 — "the command *END terminates the include file".
    Scratch s("end");
    s.put("a.k", "*KEYWORD\n*SET_PART\n7\n*END\n*SET_PART\n8\n*INCLUDE\nghost.k\n");
    auto c = readMain(s, "main.k", "*KEYWORD\n*INCLUDE\na.k\n*END\n*INCLUDE\nafter_end.k\n");
    ASSERT_EQ(c.files.size(), (size_t)1);
    bool saw8 = false;
    for (const auto& l : c.files[0].lines) if (l == "8") saw8 = true;
    ASSERT_FALSE(saw8);                        // *END 뒤 줄은 담지 않는다
    ASSERT_TRUE(c.unresolved.empty());         // *END 뒤 인클루드(ghost·after_end)는 찾지도 않는다
    ASSERT_TRUE(c.complete());
}

TEST(IncludeClosure_순환은_한_번만_읽고_말한다) {
    Scratch s("cycle");
    s.put("a.k", "*KEYWORD\n*INCLUDE\nmain.k\na.k\n*END\n");
    auto c = readMain(s, "main.k", "*KEYWORD\n*INCLUDE\na.k\n*END\n");
    ASSERT_EQ(c.files.size(), (size_t)1);
    ASSERT_EQ(c.cycles.size(), (size_t)2);     // main 으로 되돌아가기 · a 자기 자신
}

// ── 찾는 자리 ───────────────────────────────────────────────────────────────

TEST(IncludeClosure_중첩도_주_덱_폴더에서_찾는다) {
    // Vol_I 181591 — "search for files in the local directory first". 로컬 디렉터리는 주 덱 폴더다.
    // ★`sub/b.k` 에만 있는 파일은 LS-DYNA 가 못 찾는다 — 우리도 못 찾아야 한다
    //   (포함하는 파일의 폴더로 풀면 찾아 버린다 — `cleanup_nodes` 가 그랬다).
    Scratch s("local");
    s.put("sub/a.k", "*KEYWORD\n*INCLUDE\nb.k\n*END\n");
    s.put("sub/b.k", "*KEYWORD\n*END\n");
    auto c = readMain(s, "main.k", "*KEYWORD\n*INCLUDE\nsub/a.k\n*END\n");
    ASSERT_EQ(c.files.size(), (size_t)1);
    ASSERT_EQ(c.unresolved.size(), (size_t)1);
    ASSERT_EQ(c.unresolved[0].name, std::string("b.k"));
    ASSERT_FALSE(c.complete());
    // 주 덱 폴더에 있으면 찾는다.
    s.put("b.k", "*KEYWORD\n*END\n");
    auto c2 = readMain(s, "main.k", "*KEYWORD\n*INCLUDE\nsub/a.k\n*END\n");
    ASSERT_EQ(c2.files.size(), (size_t)2);
    ASSERT_TRUE(c2.complete());
}

TEST(IncludeClosure_INCLUDE_PATH_는_경로_없는_이름만) {
    // Vol_I 181591 — 못 찾고 "the filename has no path" 일 때만 탐색 경로를 본다.
    Scratch s("path");
    s.put("lib/m.k", "*KEYWORD\n*END\n");
    s.put("lib/x/y.k", "*KEYWORD\n*END\n");
    auto c = readMain(s, "main.k",
                      "*KEYWORD\n*INCLUDE_PATH_RELATIVE\nlib\n*INCLUDE\nm.k\nx/y.k\n*END\n");
    ASSERT_EQ(c.files.size(), (size_t)1);       // m.k 는 lib 에서 찾는다
    ASSERT_EQ(baseOf(c.files[0].path), std::string("m.k"));
    ASSERT_EQ(c.unresolved.size(), (size_t)1);  // x/y.k 는 경로가 있어 탐색 경로를 안 본다
    ASSERT_EQ(c.cards, (size_t)2);              // *INCLUDE_PATH 는 파일로 세지 않는다
}

TEST(IncludeClosure_없는_파일은_말한다) {
    Scratch s("missing");
    auto c = readMain(s, "main.k", "*KEYWORD\n*INCLUDE\nnope.k\n*END\n");
    ASSERT_EQ(c.files.size(), (size_t)0);
    ASSERT_EQ(c.unresolved.size(), (size_t)1);
    ASSERT_EQ(c.unresolved[0].why, std::string("없다"));
    ASSERT_EQ(c.unresolved[0].line, (size_t)3);
    ASSERT_FALSE(c.complete());
}

// ── 따라가지 않는 것 ─────────────────────────────────────────────────────────

TEST(IncludeClosure_TRANSFORM_은_따라가지_않고_말한다) {
    // 오프셋(IDNOFF…)을 모른 채 읽으면 번호가 그럴듯하게 틀린다 — 그래서 읽지 않는다.
    // `modelmeta` 는 이것을 맨 *INCLUDE 처럼 읽었다(그리고 오프셋 줄을 파일 이름으로 열려 했다).
    Scratch s("transform");
    s.put("t.k", "*KEYWORD\n*SET_PART\n5\n*END\n");
    auto c = readMain(s, "main.k",
                      "*KEYWORD\n*INCLUDE_TRANSFORM\nt.k\n100000,100000,100,100,100\n*END\n");
    ASSERT_EQ(c.files.size(), (size_t)0);
    ASSERT_EQ(c.notFollowed.size(), (size_t)1);
    ASSERT_EQ(c.notFollowed[0].keyword, std::string("*INCLUDE_TRANSFORM"));
    ASSERT_EQ(c.notFollowed[0].name, std::string("t.k"));
    ASSERT_FALSE(c.complete());
}

TEST(IncludeClosure_인클루드가_없으면_빈_닫힘이고_완전하다) {
    Scratch s("none");
    auto c = readMain(s, "main.k", "*KEYWORD\n*SET_PART\n1\n*END\n");
    ASSERT_TRUE(c.files.empty());
    ASSERT_EQ(c.cards, (size_t)0);
    ASSERT_TRUE(c.complete());
}

// ── 펼치기 — LS-DYNA 가 읽는 차례 ───────────────────────────────────────────

TEST(IncludeClosure_펼치기는_이름_줄_바로_뒤에_중첩까지) {
    Scratch s("flat");
    s.put("a.k", "*KEYWORD\n*SET_PART\nA\n*INCLUDE\nc.k\n*SET_PART\nA2\n*END\nAFTER_END\n");
    s.put("b.k", "*KEYWORD\n*SET_PART\nB\n*END\n");
    s.put("c.k", "*KEYWORD\n*SET_PART\nC\n*END\n");
    const std::string body = "*KEYWORD\n*INCLUDE\na.k\nb.k\n*SET_PART\nM\n*END\n";
    const std::string mp = s.put("main.k", body);
    const auto L = splitLines(body);
    const auto c = include_closure::read(mp, L);
    const auto f = include_closure::flatten(L, mp, c);
    const std::vector<std::string> want = {
        "*KEYWORD", "*INCLUDE",
        "a.k", "*KEYWORD", "*SET_PART", "A", "*INCLUDE",
               "c.k", "*KEYWORD", "*SET_PART", "C",          // a 안의 c 는 그 이름 줄 뒤에
               "*SET_PART", "A2",                             // a 의 *END 뒤(AFTER_END)는 없다
        "b.k", "*KEYWORD", "*SET_PART", "B",
        "*SET_PART", "M", "*END"};
    ASSERT_EQ(f.size(), want.size());
    for (size_t i = 0; i < want.size() && i < f.size(); ++i) ASSERT_EQ(f[i], want[i]);
}

TEST(IncludeClosure_펼치기는_이음_이름의_마지막_줄_뒤에) {
    Scratch s("flatcont");
    s.put("sub/long_name.k", "*KEYWORD\n*SET_PART\nX\n*END\n");
    const std::string body = "*KEYWORD\n*INCLUDE\nsub/long_ +\nname.k\n*END\n";
    const std::string mp = s.put("main.k", body);
    const auto L = splitLines(body);
    const auto c = include_closure::read(mp, L);
    ASSERT_EQ(c.files.size(), (size_t)1);
    ASSERT_EQ(c.files[0].afterLine, (size_t)4);    // 둘째 줄("name.k") 뒤
    const auto f = include_closure::flatten(L, mp, c);
    ASSERT_EQ(f[3], std::string("name.k"));
    ASSERT_EQ(f[4], std::string("*KEYWORD"));
}

TEST(IncludeClosure_못_읽은_이름은_펼치지_않고_줄을_지킨다) {
    Scratch s("flatmiss");
    const std::string body = "*KEYWORD\n*INCLUDE\nnope.k\n*SET_PART\nM\n*END\n";
    const std::string mp = s.put("main.k", body);
    const auto L = splitLines(body);
    const auto f = include_closure::flatten(L, mp, include_closure::read(mp, L));
    ASSERT_EQ(f.size(), L.size());
    for (size_t i = 0; i < L.size(); ++i) ASSERT_EQ(f[i], L[i]);
}

// ── 차례와 경로만(`readPaths`) — 흘려 읽는 소비자(cleanup-nodes)용 · 2026-10-17 ─────────────────
// 담는 판(`read`)과 **같은 규칙**이어야 한다 — 갈리면 두 소비자가 다른 파일을 본다. 예전 cleanup-nodes 의 자기 재귀는
// 9단째 인클루드를 훑지 않아 거기 요소가 쓰는 절점을 지웠다.

TEST(IncludeClosure_readPaths_는_read_와_같은_파일_같은_차례) {
    Scratch s("paths");
    s.put("a.k", "*KEYWORD\n*INCLUDE\nb.k\n*END\n*INCLUDE\nghost.k\n");
    s.put("b.k", "*KEYWORD\n*SET_PART\n1\n*END\n");
    s.put("long_name.k", "*KEYWORD\n*END\n");
    const std::string body = "*KEYWORD\n*INCLUDE\na.k\nlong_ +\nname.k\nmissing.k\n*INCLUDE_TRANSFORM\nt.k\n*END\n";
    const std::string mp = s.put("main.k", body);
    const auto c1 = include_closure::read(mp, splitLines(body));
    const auto c2 = include_closure::readPaths(mp);
    ASSERT_EQ(c2.files.size(), c1.files.size());
    for (size_t k = 0; k < c1.files.size(); ++k) {
        ASSERT_EQ(c2.files[k].path, c1.files[k].path);
        ASSERT_EQ(c2.files[k].depth, c1.files[k].depth);
        ASSERT_EQ(c2.files[k].fromLine, c1.files[k].fromLine);
        ASSERT_EQ(c2.files[k].afterLine, c1.files[k].afterLine);
        ASSERT_TRUE(c2.files[k].lines.empty());           // 줄은 담지 않는다
    }
    ASSERT_EQ(c2.unresolved.size(), c1.unresolved.size());  // missing.k (ghost.k 는 *END 뒤라 찾지도 않는다)
    ASSERT_EQ(c2.unresolved[0].line, c1.unresolved[0].line);
    ASSERT_EQ(c2.notFollowed.size(), (size_t)1);
    ASSERT_EQ(c2.notFollowed[0].line, c1.notFollowed[0].line);
    ASSERT_EQ(c2.cards, c1.cards);
}

TEST(IncludeClosure_readPaths_깊이_상한을_말한다) {
    Scratch s("pdeep");
    for (int k = 1; k <= 3; ++k)
        s.put("d" + std::to_string(k) + ".k", "*KEYWORD\n*INCLUDE\nd" + std::to_string(k + 1) + ".k\n*END\n");
    s.put("d4.k", "*KEYWORD\n*END\n");
    const std::string mp = s.put("main.k", "*KEYWORD\n*INCLUDE\nd1.k\n*END\n");
    const auto ok = include_closure::readPaths(mp, 4);
    ASSERT_EQ(ok.files.size(), (size_t)4);
    ASSERT_FALSE(ok.depthCut);
    const auto cut = include_closure::readPaths(mp, 3);
    ASSERT_EQ(cut.files.size(), (size_t)3);
    ASSERT_TRUE(cut.depthCut);
    ASSERT_FALSE(cut.complete());
}

// ── 홀로 서는 한 덱으로 펼치기(`inlined`) — 고쳐 쓰는 op 의 `flatten_includes` · 2026-10-17 ─────────────────

TEST(IncludeClosure_inlined_는_카드를_지우고_본문을_차례대로_넣는다) {
    Scratch s("inl");
    s.put("a.k", "*KEYWORD\n*NODE\n1\n*INCLUDE\nb.k\n*END\n*NODE\n99\n");
    s.put("b.k", "*KEYWORD\n*NODE\n2\n*END\n");
    s.put("c.k", "*NODE\n3\n");
    const std::string body = "*KEYWORD\n*TITLE\nt\n*INCLUDE\na.k\n$ 주석\nc.k\n*PART\np\n*END\n";
    const std::string mp = s.put("main.k", body);
    const auto L = splitLines(body);
    const auto c = include_closure::read(mp, L);
    std::vector<std::string> out;
    std::string why;
    ASSERT_TRUE(include_closure::inlined(L, mp, c, out, why));
    // *KEYWORD 하나(주 덱 것) · a 의 *NODE 1 · b 의 *NODE 2(a 의 *INCLUDE 자리) · c 의 *NODE 3 · *PART — *INCLUDE 와 이름 줄은 없다
    const std::vector<std::string> want = {"*KEYWORD", "*TITLE", "t", "*NODE", "1", "*NODE", "2", "*NODE", "3",
                                           "*PART", "p", "*END"};
    ASSERT_EQ(out.size(), want.size());
    for (size_t i = 0; i < want.size(); ++i) ASSERT_EQ(out[i], want[i]);
}

// 펼친 줄마다의 자리(2026-11-07 · `apply_carryover_plan` 판 2) — 닫힘을 훑는 읽기 전용 검사가 「그 인클루드 파일 몇째 줄」을 말한다
TEST(IncludeClosure_inlined_는_줄마다_온_파일과_줄을_낸다) {
    Scratch s("inlorg");
    s.put("a.k", "*KEYWORD\n*NODE\n1\n*INCLUDE\nb.k\n*END\n*NODE\n99\n");
    s.put("b.k", "*KEYWORD\n*NODE\n2\n*END\n");
    s.put("c.k", "*NODE\n3\n");
    const std::string body = "*KEYWORD\n*TITLE\nt\n*INCLUDE\na.k\n$ 주석\nc.k\n*PART\np\n*END\n";
    const std::string mp = s.put("main.k", body);
    const auto L = splitLines(body);
    const auto c = include_closure::read(mp, L);
    std::vector<std::string> out;
    std::vector<include_closure::LineOrigin> org;
    std::string why;
    ASSERT_TRUE(include_closure::inlined(L, mp, c, out, why, &org));
    ASSERT_EQ(org.size(), out.size());
    ASSERT_EQ(c.files.size(), static_cast<size_t>(3));   // a · b(a 가 끌어온) · c — 깊이 우선
    const size_t M = include_closure::LineOrigin::kMain;
    const std::vector<std::pair<size_t, size_t>> want = {{M, 0}, {M, 1}, {M, 2}, {0, 1}, {0, 2}, {1, 1}, {1, 2}, {2, 0}, {2, 1},
                                                         {M, 7}, {M, 8}, {M, 9}};
    ASSERT_EQ(org.size(), want.size());
    for (size_t i = 0; i < want.size(); ++i) {
        ASSERT_EQ(org[i].file, want[i].first);
        ASSERT_EQ(org[i].line, want[i].second);
    }
}

// 인클루드 파일 맨 앞 UTF-8 BOM(2026-11-07 적대적 검토 #2) — 떼지 않으면 첫 줄의 키워드가 데이터 줄로 보였다. BOM 뒤 첫 키워드가 `*INCLUDE` 면
// 그 중첩 인클루드를 따라가지 못했고(닫힘에서 빠진다), 세트 · 접촉이면 그 블록을 훑는 검사가 통째로 못 보았다
TEST(IncludeClosure_인클루드_파일_맨_앞_BOM_은_뗀다) {
    Scratch s("bom");
    s.put("a.k", "\xEF\xBB\xBF*INCLUDE\nb.k\n*SET_NODE_LIST\n        77\n         5\n");
    s.put("b.k", "*NODE\n       5\n");
    const auto c = readMain(s, "main.k", "*KEYWORD\n*INCLUDE\na.k\n*END\n");
    ASSERT_TRUE(c.complete());
    ASSERT_EQ(c.files.size(), static_cast<size_t>(2));   // a 와 a 가 끌어온 b — BOM 뒤 *INCLUDE 를 따라갔다
    ASSERT_EQ(baseOf(c.files[1].path), std::string("b.k"));
    ASSERT_EQ(c.files[0].lines[0], std::string("*INCLUDE"));   // 줄에 BOM 이 남지 않는다
}

TEST(IncludeClosure_inlined_는_펼칠_수_없으면_까닭을_댄다) {
    Scratch s("inlbad");
    s.put("w.k", "*KEYWORD I10=Y\n*NODE\n1\n");
    s.put("cyc.k", "*INCLUDE\nmain.k\n");
    {
        const std::string body = "*KEYWORD\n*INCLUDE\nnope.k\n*END\n";
        const std::string mp = s.put("main.k", body);
        std::vector<std::string> out;
        std::string why;
        ASSERT_FALSE(include_closure::inlined(splitLines(body), mp, include_closure::read(mp, splitLines(body)), out, why));
        ASSERT_TRUE(why.find("nope.k") != std::string::npos);
    }
    {
        const std::string body = "*KEYWORD\n*INCLUDE\nw.k\n*END\n";             // 인클루드의 *KEYWORD 폭이 다르다
        const std::string mp = s.put("main.k", body);
        std::vector<std::string> out;
        std::string why;
        ASSERT_FALSE(include_closure::inlined(splitLines(body), mp, include_closure::read(mp, splitLines(body)), out, why));
        ASSERT_TRUE(why.find("폭") != std::string::npos);
    }
    {
        const std::string body = "*KEYWORD\n*INCLUDE\ncyc.k\n*END\n";           // 순환
        const std::string mp = s.put("main.k", body);
        std::vector<std::string> out;
        std::string why;
        ASSERT_FALSE(include_closure::inlined(splitLines(body), mp, include_closure::read(mp, splitLines(body)), out, why));
        ASSERT_TRUE(why.find("순환") != std::string::npos);
    }
}

TEST(IncludeClosure_FlatDeck_는_인클루드가_없으면_쓰지_않고_있으면_지운다) {
    Scratch s("flat");
    const std::string plain = s.put("plain.k", "*KEYWORD\n*NODE\n1\n*END\n");
    s.put("b.k", "*NODE\n2\n");
    const std::string mp = s.put("m.k", "*KEYWORD\n*INCLUDE\nb.k\n*END\n");
    std::string why, tmp;
    {
        include_closure::FlatDeck f;
        ASSERT_TRUE(f.make(plain, why));
        ASSERT_FALSE(f.active());
        ASSERT_EQ(f.path(), plain);
    }
    {
        include_closure::FlatDeck f;
        ASSERT_TRUE(f.make(mp, why));
        ASSERT_TRUE(f.active());
        ASSERT_EQ(f.files(), (size_t)1);
        tmp = f.path();
        ASSERT_TRUE(fs::exists(tmp));
        ASSERT_EQ(fs::path(tmp).parent_path(), fs::path(mp).parent_path());   // 주 덱 옆 — 상대 경로 기준이 같다
    }
    ASSERT_FALSE(fs::exists(tmp));                                            // 소멸자가 지웠다
}

TEST(IncludeClosure_sameFile_은_철자_절대경로_하드링크를_같다고_본다) {
    // 쓸 파일이 입력 덱을 덮는지(2026-11-07 검토 #6 — extract-parts 의 output == model 이 입력을 비웠다). 아직 없는 산출은 정규 경로로 견준다
    Scratch s("same");
    const std::string m = s.put("d/m.k", "*KEYWORD\n*END\n");
    const std::string inc = s.put("d/inc.k", "*NODE\n");
    ASSERT_TRUE(include_closure::sameFile(m, m));
    ASSERT_TRUE(include_closure::sameFile(m, (s.root / "d" / "." / "m.k").string()));
    ASSERT_TRUE(include_closure::sameFile(m, (s.root / "d" / ".." / "d" / "m.k").string()));
    const std::string hard = (s.root / "d" / "hard.k").string();
    fs::create_hard_link(m, hard);
    ASSERT_TRUE(include_closure::sameFile(hard, m));
    ASSERT_FALSE(include_closure::sameFile(m, inc));
    ASSERT_FALSE(include_closure::sameFile((s.root / "d" / "out.k").string(), m));   // 없는 파일
    ASSERT_FALSE(include_closure::sameFile("", m));
    std::string w, r;
    ASSERT_TRUE(include_closure::clobberPair({(s.root / "d" / "out.k").string(), inc}, {m, inc}, w, r));
    ASSERT_EQ(w, inc);
    ASSERT_EQ(r, inc);
    ASSERT_TRUE(include_closure::clobberPair({(s.root / "d" / "o.k").string(), (s.root / "d" / "." / "o.k").string()}, {m}, w, r));
    ASSERT_FALSE(include_closure::clobberPair({(s.root / "d" / "out.k").string(), std::string()}, {m, inc}, w, r));
}

TEST(IncludeClosure_refs_는_이름마다_어떻게_됐는지_적는다) {
    // 흘려 읽는 소비자(extract-parts)가 자기 걸음의 이름 줄에서 이것을 물어 같은 규칙으로 따라간다(2026-11-07 재검토 N3 · D1)
    Scratch s("refs");
    s.put("a.k", "*KEYWORD\n*INCLUDE\nb.k\n*END\n");
    s.put("b.k", "*KEYWORD\n*NODE\n1\n*END\n");
    s.put("lib/t.k", "*NODE\n2\n");
    const std::string body = "*KEYWORD\n*INCLUDE\na.k\nnope.k\nb.k\n*INCLUDE_PATH\nlib\n*INCLUDE_TRANSFORM\nt.k\n*END\n";
    const std::string mp = s.put("m.k", body);
    const auto c = include_closure::readPaths(mp);
    using W = include_closure::NameRef::What;
    ASSERT_EQ(c.refs.size(), (size_t)4);                       // a.k · b.k(a 안) · nope.k · b.k(두 번째 — 순환/이미 읽음)
    ASSERT_TRUE(c.refs[0].what == W::Followed);
    ASSERT_EQ(c.refs[0].file, mp);
    ASSERT_EQ(c.refs[0].lastLine, (size_t)3);
    ASSERT_EQ(baseOf(c.refs[0].path), std::string("a.k"));
    ASSERT_TRUE(c.refs[1].what == W::Followed);                // a.k 안의 b.k
    ASSERT_EQ(c.refs[1].lastLine, (size_t)3);
    ASSERT_TRUE(c.refs[2].what == W::Unresolved);
    ASSERT_EQ(c.refs[2].name, std::string("nope.k"));
    ASSERT_TRUE(c.refs[3].what == W::Cycle);                   // 이미 읽은 b.k
    ASSERT_EQ(c.notFollowed.size(), (size_t)1);
    ASSERT_EQ(baseOf(c.notFollowed[0].path), std::string("t.k"));   // *INCLUDE_PATH 폴더에서 찾았다 — 읽지는 않는다
    // 깊이 상한 — 사슬이 상한을 넘으면 그 이름이 DepthCut 이다
    Scratch d("refs_depth");
    for (int k = 1; k <= 3; ++k)
        d.put("c" + std::to_string(k) + ".k", k < 3 ? "*INCLUDE\nc" + std::to_string(k + 1) + ".k\n" : "*NODE\n1\n");
    const std::string m2 = d.put("m.k", "*KEYWORD\n*INCLUDE\nc1.k\n*END\n");
    const auto c2 = include_closure::readPaths(m2, 2);
    ASSERT_TRUE(c2.depthCut);
    ASSERT_TRUE(c2.refs.back().what == W::DepthCut);
    ASSERT_EQ(baseOf(c2.refs.back().name), std::string("c3.k"));
}

TEST(IncludeClosure_readerMax_와_흘려_읽기는_스칼라_절점_번호도_센다) {
    // `*NODE_SCALAR` · `_VALUE` 의 NID 는 `*NODE` 와 한 공간이다(Vol_I 214757) — 리더는 `*NODE` 만 담으니 새 절점 번호의 바닥
    // (tetremesh · meshfix · cclip)이 스칼라 절점 번호를 몰랐다(셋째 묶음)
    Scratch s("readermax_scalar");
    s.put("x.k", "*KEYWORD\n*NODE\n       5             0.0             0.0             0.0\n*NODE_SCALAR\n     900       1\n*END\n");
    const std::string m = s.put("m.k", "*KEYWORD\n*INCLUDE\nx.k\n*NODE_SCALAR_VALUE\n     950             0.0             0.0             0.0       1\n*END\n");
    std::vector<std::string> mainLines;
    {
        std::ifstream in(m);
        for (std::string l; std::getline(in, l);) mainLines.push_back(l);
    }
    const auto c = include_closure::read(m, mainLines);
    const auto rm = include_closure::readerMax(mainLines, c);
    ASSERT_EQ(rm.node, 900);                       // 인클루드의 *NODE 5 와 *NODE_SCALAR 900 의 큰 쪽(주 덱은 부르는 쪽이 센다)
    ASSERT_EQ(scalarNodeMaxIdFile(m), 950);        // 주 덱을 흘려 읽는 판 — 줄을 담지 않는다
    ASSERT_EQ(scalarNodeMaxIdFile(s.put("i10.k", "*KEYWORD I10=Y\n*NODE_SCALAR\n  12345678         1\n*END\n")), 12345678);
    // 맨 앞 BOM 은 떼고 읽는다 — 안 떼면 `*KEYWORD I10=Y` 줄을 키워드로 못 알아봐 번호를 8칸(1234)으로 읽었다(실측 11-21 —
    // meshfix 가 스칼라 절점 900000 을 9000 으로 읽어 새 절점을 9001 부터 냈다)
    ASSERT_EQ(scalarNodeMaxIdFile(s.put("i10_bom.k", "\xEF\xBB\xBF*KEYWORD I10=Y\n*NODE_SCALAR\n  12345678         1\n*END\n")),
              12345678);
    ASSERT_EQ(scalarNodeMaxIdFile((s.root / "없다.k").string()), 0);
}

TEST(IncludeClosure_이름_뒤의_폭_부호는_그_파일의_키워드_줄에_실린다) {
    // Vol_I 19349-19351 — `*INCLUDE +` · `*INCLUDE+` 는 그 파일의 카드가 LONG, `-` 는 표준이라는 뜻이다(2026-12-23)
    using include_closure::includeSign;
    using include_closure::signedKeyword;
    ASSERT_EQ(includeSign("*INCLUDE +"), '+');
    ASSERT_EQ(includeSign("*INCLUDE-"), '-');
    ASSERT_EQ(includeSign("*include   -"), '-');
    ASSERT_EQ(includeSign("*INCLUDE"), '\0');
    ASSERT_EQ(includeSign("*INCLUDE_PATH +"), '\0');
    ASSERT_EQ(includeSign(" *INCLUDE +"), '\0');                    // 1열 규칙
    ASSERT_EQ(signedKeyword("*NODE", '+'), std::string("*NODE +"));
    ASSERT_EQ(signedKeyword("*NODE -", '+'), std::string("*NODE -"));   // 제 접미사가 이긴다
    ASSERT_EQ(signedKeyword("*NODE%", '+'), std::string("*NODE%"));
    ASSERT_EQ(signedKeyword("*KEYWORD LONG=Y", '-'), std::string("*KEYWORD LONG=Y"));
    ASSERT_EQ(signedKeyword("*NODE", '\0'), std::string("*NODE"));
    Scratch s("signed_include");
    s.put("b.k", "*NODE\n1\n");
    s.put("a.k", "*INCLUDE\nb.k\n*ELEMENT_SOLID %\n2\n");
    s.put("c.k", "*NODE\n3\n");
    const std::string m = s.put("m.k", "*KEYWORD\n*INCLUDE+\na.k\n*INCLUDE\nc.k\n*END\n");
    std::vector<std::string> mainLines;
    {
        std::ifstream in(m);
        for (std::string l; std::getline(in, l);) mainLines.push_back(l);
    }
    const auto c = include_closure::read(m, mainLines);
    ASSERT_TRUE(c.complete());
    ASSERT_EQ(c.files.size(), (size_t)3);                            // a.k · b.k(부호를 물려받는다) · c.k(부호 없음)
    ASSERT_EQ(c.files[0].lines[2], std::string("*ELEMENT_SOLID %"));
    ASSERT_EQ(c.files[1].sign, '+');
    ASSERT_EQ(c.files[1].lines[0], std::string("*NODE +"));
    ASSERT_EQ(c.files[2].sign, '\0');
    ASSERT_EQ(c.files[2].lines[0], std::string("*NODE"));
    const auto p = include_closure::readPaths(m);
    ASSERT_EQ(p.files.size(), (size_t)3);
    ASSERT_EQ(p.files[1].sign, '+');
    ASSERT_EQ(p.files[2].sign, '\0');
    std::vector<std::string> flat;
    std::string why;
    ASSERT_TRUE(!include_closure::inlined(mainLines, m, c, flat, why));   // 한 폭으로 펼쳐 쓰지 않는다
    ASSERT_TRUE(why.find("칸 폭을 바꾼다") != std::string::npos);
}
