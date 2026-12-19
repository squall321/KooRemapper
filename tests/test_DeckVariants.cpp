// deck_variants 순수 읽기(값 지문 · 파이썬 repr · 정의 · 후보 · 기저 머리 · 일괄 열쇠)를 못 박는 단위 시험 — 값 지문은 pyKooCAE 고정 벡터와 맞댄다
#include "TestFramework.h"

#include "parser/DeckVariants.h"

#include <string>
#include <vector>

using namespace KooRemapper;

namespace {
std::vector<variants::Variable> dvVars(const std::string& text) {
    std::vector<variants::Variable> v;
    std::vector<variants::Problem> p;
    variants::parseVariables(text, v, p);
    return v;
}
json::Value dvJson(const std::string& text) {
    json::Value v;
    std::string err;
    json::parse(text, v, err);
    return v;
}
std::string dvProblems(const std::string& text) {
    std::vector<variants::Variable> v;
    std::vector<variants::Problem> p;
    variants::parseVariables(text, v, p);
    std::string s;
    for (const auto& x : p) s += x.detail + "\n";
    return s;
}
}  // namespace

TEST(DeckVariants_pyFloatRepr_는_파이썬_repr_과_같다) {
    struct C { double v; const char* want; };
    const C cs[] = {
        {0.1, "0.1"}, {1.0, "1.0"}, {5.0, "5.0"}, {1e-07, "1e-07"}, {1234570.0, "1234570.0"}, {2000000.0, "2000000.0"},
        {-0.123457, "-0.123457"}, {0.0001, "0.0001"}, {1e-05, "1e-05"}, {1e+16, "1e+16"}, {1000000000000000.0, "1000000000000000.0"},
        {9999999999999998.0, "9999999999999998.0"}, {123456.0, "123456.0"}, {1.5e-07, "1.5e-07"}, {1.23e+100, "1.23e+100"},
        {-2.5, "-2.5"}, {0.8, "0.8"}, {1.2, "1.2"}, {3.3, "3.3"}, {1e+22, "1e+22"}, {5e-324, "5e-324"},
        {1.7976931348623157e+308, "1.7976931348623157e+308"}, {0.30000000000000004, "0.30000000000000004"}, {100.0, "100.0"},
        {-0.0001, "-0.0001"}, {1.2345678901234567e+19, "1.2345678901234567e+19"}, {9007199254740992.0, "9007199254740992.0"},
        {0.3333333333333333, "0.3333333333333333"}, {0.0, "0.0"}, {-0.0, "-0.0"},
    };
    for (const auto& c : cs) ASSERT_EQ(variants::pyFloatRepr(c.v), std::string(c.want));
}

TEST(DeckVariants_canonicalJson_은_json_dumps_sort_keys_와_같다) {
    // 파이썬 json.dumps(json.loads(…), sort_keys=True, separators=(",", ":"), ensure_ascii=False) 로 잰 글
    const auto v = dvJson("{\"b\":[1,2.50,\"한글\\n\\u0001\",{\"z\":null,\"a\":true}],\"a\":1e2,\"\\u00e9\":-0.0,\"c\":1E-7}");
    ASSERT_EQ(variants::canonicalJson(v), std::string("{\"a\":100.0,\"b\":[1,2.5,\"한글\\n\\u0001\",{\"a\":true,\"z\":null}],\"c\":1e-07,\"é\":-0.0}"));
}

TEST(DeckVariants_값_지문은_pyKooCAE_고정_벡터_셋과_같다) {
    // pyKooCAE tests/test_study_candidate_id_contract.py(main 808e8862) 의 VARS · CASES 그대로(계약 §7 v1.6 — 후보 id = 설계안 id 셈)
    // pyKooCAE 의 정의는 kind 를 적지 않으면 deck_param 이다 — 우리 리더는 deck_param 에 param 을 요구하니 셈만 보려고 morph_basis 로 적는다(고르기는 mat)
    const auto vars = dvVars(
        "[{\"name\": \"a_len\", \"kind\": \"morph_basis\", \"bounds\": [0.0, 10.0]},"
        " {\"name\": \"b_cnt\", \"kind\": \"morph_basis\", \"bounds\": [-5, 5], \"integer\": true},"
        " {\"name\": \"c_pick\", \"kind\": \"deck_param\", \"param\": \"mat\", \"target\": \"pid:1\", \"choices\": [\"x1\", \"x2\", \"wide\"]},"
        " {\"name\": \"d_small\", \"kind\": \"morph_basis\", \"bounds\": [-1.0, 1.0]},"
        " {\"name\": \"e_big\", \"kind\": \"morph_basis\", \"bounds\": [0.0, 2e6]}]");
    ASSERT_EQ(vars.size(), size_t(5));
    // 고르기 셈은 수 원소도 본다 — 계약 벡터의 c_pick 은 [1, 2, "wide"] 다(mat 은 글만 받으니 여기서 고르기 칸을 바꿔 셈만 잰다)
    auto v = vars;
    v[2].choices = dvJson("[1, 2, \"wide\"]").arr;
    struct C { const char* values; const char* text; const char* id; };
    const C cs[] = {
        {"{\"a_len\": 5, \"b_cnt\": 2.5, \"c_pick\": 1.0, \"d_small\": -0.0, \"e_big\": 1234567}",
         "[[\"a_len\",5.0],[\"b_cnt\",3],[\"c_pick\",1],[\"d_small\",0.0],[\"e_big\",1234570.0]]", "2fda0c76c73e"},
        {"{\"a_len\": 0.1, \"b_cnt\": -2.5, \"c_pick\": \"wide\", \"d_small\": 1e-7, \"e_big\": 2e6}",
         "[[\"a_len\",0.1],[\"b_cnt\",-2],[\"c_pick\",\"wide\"],[\"d_small\",1e-07],[\"e_big\",2000000.0]]", "73abb5945c30"},
        {"{\"a_len\": 10.0000000001, \"b_cnt\": 4.49, \"c_pick\": 2, \"d_small\": -0.123456789, \"e_big\": 0}",
         "[[\"a_len\",10.0],[\"b_cnt\",4],[\"c_pick\",2],[\"d_small\",-0.123457],[\"e_big\",0.0]]", "f74ba5f861d3"},
    };
    for (const auto& c : cs) {
        std::map<std::string, variants::NormValue> n;
        std::string why;
        ASSERT_TRUE(variants::normalizeValues(v, dvJson(c.values), n, why));
        ASSERT_EQ(variants::candidateText(n), std::string(c.text));
        ASSERT_EQ(variants::candidateId(n), std::string(c.id));
    }
}

TEST(DeckVariants_정규화는_빠짐_모르는_이름_경계_밖_고르기_밖을_거절한다) {
    const auto vars = dvVars("[{\"name\": \"t\", \"kind\": \"morph_basis\", \"bounds\": [0.8, 2.0]},"
                             " {\"name\": \"m\", \"param\": \"mat\", \"target\": \"pid:3\", \"choices\": [\"A\", \"B\"]}]");
    ASSERT_EQ(vars.size(), size_t(2));
    std::map<std::string, variants::NormValue> n;
    std::string why;
    ASSERT_FALSE(variants::normalizeValues(vars, dvJson("{\"t\": 1.0}"), n, why));                          // 빠짐
    ASSERT_FALSE(variants::normalizeValues(vars, dvJson("{\"t\": 1.0, \"m\": \"A\", \"x\": 1}"), n, why));  // 모르는 이름
    ASSERT_FALSE(variants::normalizeValues(vars, dvJson("{\"t\": 2.1, \"m\": \"A\"}"), n, why));            // 경계 밖
    ASSERT_FALSE(variants::normalizeValues(vars, dvJson("{\"t\": 1.0, \"m\": \"C\"}"), n, why));            // 고르기 밖
    ASSERT_FALSE(variants::normalizeValues(vars, dvJson("{\"t\": true, \"m\": \"A\"}"), n, why));           // 불은 수가 아니다
    ASSERT_TRUE(variants::normalizeValues(vars, dvJson("{\"t\": 2.0000000001, \"m\": \"B\"}"), n, why));    // 경계 오차 안 — 경계로 자름
    ASSERT_EQ(variants::candidateText(n), std::string("[[\"m\",\"B\"],[\"t\",2.0]]"));
}

TEST(DeckVariants_정의_리더는_꼴_밖을_전부_모아_거절한다) {
    // cad_op · 모르는 param · 꼴에 안 맞는 대상 · 빠진 꼴별 칸 · bounds 와 choices 둘 다 · FS 2 이상 · 두께 0 · 같은 대상 두 번(모르는 칸은 지나보낸다 — D7)
    const std::string p = dvProblems(
        "[{\"name\": \"a\", \"kind\": \"cad_op\", \"bounds\": [0, 1]},"
        " {\"name\": \"b\", \"param\": \"wobble\", \"target\": \"pid:1\", \"bounds\": [0, 1]},"
        " {\"name\": \"c\", \"param\": \"friction\", \"target\": \"pid:1\", \"bounds\": [0, 1]},"
        " {\"name\": \"d\", \"param\": \"move\", \"target\": \"pid:1\", \"bounds\": [0, 1]},"
        " {\"name\": \"e\", \"param\": \"shell_t\", \"target\": \"pid:1\", \"bounds\": [0.5, 1], \"direciton\": [0, 0, 1]},"
        " {\"name\": \"f\", \"param\": \"shell_t\", \"target\": \"pid:2\", \"bounds\": [0.5, 1], \"choices\": [1, 2]},"
        " {\"name\": \"g\", \"param\": \"friction\", \"target\": \"contact:id:4\", \"bounds\": [0, 2]},"
        " {\"name\": \"h\", \"param\": \"shell_t\", \"target\": \"pid:5\", \"bounds\": [0, 1]},"
        " {\"name\": \"i\", \"param\": \"shell_t\", \"target\": \"pids:6,7\", \"bounds\": [0.1, 1]},"
        " {\"name\": \"j\", \"param\": \"shell_t\", \"target\": \"pid:7\", \"bounds\": [0.1, 1]},"
        " {\"name\": \"k\", \"param\": \"gap\", \"target\": \"pid:8\", \"other\": \"pid:8\", \"direction\": [0, 0, -1], \"bounds\": [0, 1]}]");
    for (const char* want : {"cad_op 는 StepForge", "'wobble'", "friction 는 contact:id", "칸 'direction' 가 없다",
                             "bounds(수) 와 choices(고르기) 가운데 하나만", "FS 는 0 이상 2 미만", "셸 두께는 0 보다 커야", "같은 대상",
                             "옮길 쪽과 상대 쪽에 함께"})
        ASSERT_TRUE(p.find(want) != std::string::npos);
    ASSERT_TRUE(p.find("모르는 칸") == std::string::npos);
}

TEST(DeckVariants_일괄_열쇠는_정의_차례_모르는_칸_출력_꼴_판을_담고_수_글자에_걸리지_않는다) {
    // D2 정의 차례 · D7 모르는 칸 · unit null · D13 수 글자 · Q-e 출력 꼴 판(사용자 결정 12-19 「VA 검토 결정」)
    const std::string mv = "{\"name\": \"mv\", \"param\": \"move\", \"target\": \"pid:1\", \"direction\": [1, 0, 0], \"bounds\": [0, 5]}";
    const std::string rt = "{\"name\": \"rt\", \"param\": \"rotate\", \"target\": \"pid:1\", \"axis\": [0, 0, 1], \"pivot\": [0, 0, 0], \"bounds\": [0, 90]}";
    const std::string sha(64, 'c');
    const auto ab = dvVars("[" + mv + ", " + rt + "]"), ba = dvVars("[" + rt + ", " + mv + "]");
    ASSERT_TRUE(variants::batchKey(sha, {}, ab, {}) != variants::batchKey(sha, {}, ba, {}));
    const auto n1 = dvVars("[{\"name\": \"mv\", \"param\": \"move\", \"target\": \"pid:1\", \"direction\": [1.0, 0, -0.0], \"bounds\": [0.0, 5.0]}]");
    const auto n0 = dvVars("[" + mv + "]");
    ASSERT_EQ(variants::batchKey(sha, {}, n0, {}), variants::batchKey(sha, {}, n1, {}));
    std::vector<variants::Variable> u;
    std::vector<variants::Problem> pr;
    ASSERT_TRUE(variants::parseVariables("[{\"name\": \"mv\", \"param\": \"move\", \"target\": \"pid:1\", \"direction\": [1, 0, 0], \"bounds\": [0, 5],"
                                         " \"title\": \"lid\", \"unit\": null}]", u, pr));
    ASSERT_TRUE(variants::batchKey(sha, {}, u, {}) != variants::batchKey(sha, {}, n0, {}));
    // 열쇠의 글 — 출력 꼴 판이 든다 · 값이 정수인 실수는 정수 글
    json::Value root;
    root.type = json::Value::Type::Object;
    json::Value x;
    x.type = json::Value::Type::Real;
    x.d = 2.0;
    root.obj = {{"b", x}, {"a", x}};
    ASSERT_EQ(variants::keyJson(root), std::string("{\"a\":2,\"b\":2}"));
    ASSERT_EQ(variants::kOutputFormat, 2LL);
}

TEST(DeckVariants_대상_글은_다섯_꼴만_받는다) {
    variants::Target t;
    std::string why;
    ASSERT_TRUE(variants::parseTarget("pids:3, 4,5", t, why));
    ASSERT_EQ(t.ids.size(), size_t(3));
    ASSERT_TRUE(variants::parseTarget("contact:title:BAT_TO_CASE", t, why));
    ASSERT_EQ(t.title, std::string("BAT_TO_CASE"));
    ASSERT_FALSE(variants::parseTarget("pid:3,4", t, why));
    ASSERT_FALSE(variants::parseTarget("pids:3,3", t, why));
    ASSERT_FALSE(variants::parseTarget("pid:0", t, why));
    ASSERT_FALSE(variants::parseTarget("part:3", t, why));
}

TEST(DeckVariants_기저_머리는_계약_칸과_표본_칸을_받고_모르는_칸은_거절한다) {
    const std::string ok =
        "{\"format\": \"hwax-morph-basis\", \"version\": 1, \"key\": \"k\", \"base_deck_sha256\": \"" + std::string(64, 'a') + "\","
        " \"deck\": {\"sha256\": \"" + std::string(64, 'a') + "\", \"includes\": [], \"deck_id\": \"x\"},"
        " \"variable\": \"rib_t\", \"unit\": \"mm\", \"bounds\": [0.8, 2.0], \"baseline\": 1.0, \"delta\": 0.06, \"field\": \"b.bin\", \"nodes\": 2,"
        " \"layout\": [{\"name\": \"node\", \"dtype\": \"<u4\", \"offset\": 0, \"count\": 2},"
        "             {\"name\": \"disp\", \"dtype\": \"<f8\", \"offset\": 8, \"shape\": [2, 3], \"unit\": \"mm\"},"
        "             {\"name\": \"kind\", \"dtype\": \"<u1\", \"offset\": 56, \"count\": 2, \"codes\": {}, \"shared_bit\": 8}],"
        " \"valid\": [0.8, 2.0], \"nonlinearity\": 1e-14, \"nonlinearity_parts\": {}, \"pids\": [2], \"points\": [], \"op\": {},"
        " \"files\": [{\"name\": \"b.bin\", \"sha256\": \"" + std::string(64, 'b') + "\", \"bytes\": 58}]}";
    variants::BasisHead h;
    std::vector<variants::Problem> p;
    ASSERT_TRUE(variants::parseBasisHead(ok, h, p));
    ASSERT_EQ(h.head.nodes, 2LL);
    ASSERT_EQ(h.head.kind.offset, 56LL);
    ASSERT_EQ(h.fieldBytes, 58LL);
    // 모르는 칸 · valid 가 기준값을 안 품음 · deck.sha256 이 다름
    std::string bad = ok;
    bad.replace(bad.find("\"op\": {}"), 8, "\"opx\": {}");
    bad.replace(bad.find("\"valid\": [0.8, 2.0]"), 19, "\"valid\": [1.1, 2.0]");
    p.clear();
    ASSERT_FALSE(variants::parseBasisHead(bad, h, p));
    std::string all;
    for (const auto& x : p) all += x.detail + "\n";
    ASSERT_TRUE(all.find("모르는 칸 'opx'") != std::string::npos);
    ASSERT_TRUE(all.find("기준값(baseline)을 품지 않는다") != std::string::npos);
}

TEST(DeckVariants_일괄_열쇠는_정의_적힌_꼴과_무관하고_내용이_바뀌면_바뀐다) {
    const auto a = dvVars("[{\"name\": \"t\", \"param\": \"shell_t\", \"target\": \"pid:3\", \"bounds\": [0.80, 2.0]}]");
    const auto b = dvVars("[{\"bounds\": [0.8, 2.00], \"target\": \"pid:3\", \"param\": \"shell_t\", \"name\": \"t\"}]");
    const auto c = dvVars("[{\"name\": \"t\", \"param\": \"shell_t\", \"target\": \"pid:4\", \"bounds\": [0.8, 2.0]}]");
    const std::string sha(64, 'c');
    ASSERT_EQ(variants::batchKey(sha, {}, a, {}), variants::batchKey(sha, {}, b, {}));
    ASSERT_TRUE(variants::batchKey(sha, {}, a, {}) != variants::batchKey(sha, {}, c, {}));
    ASSERT_TRUE(variants::batchKey(sha, {}, a, {}) != variants::batchKey(std::string(64, 'd'), {}, a, {}));
    ASSERT_EQ(variants::batchKey(sha, {}, a, {}).size(), size_t(12));
    // 고정 값 — sha256({"bases":[],"deck":"c…","includes":[],"output_format":2,"variables":[{"bounds":[0.8,2],"name":"t","param":"shell_t","target":"pid:3"}]}) 앞 12
    // (출력 꼴 판이 열쇠에 든다 — Q-e · 수 글자 정규화 — D13)
    ASSERT_EQ(variants::batchKey(sha, {}, a, {}), std::string("8436f48bb815"));
}

TEST(DeckVariants_op_칸은_assemble_설정_글로_값을_넣고_객체_칸은_거절한다) {
    const auto v = dvVars("[{\"name\": \"ez\", \"param\": \"op\", \"op\": {\"type\": \"squeeze\", \"target_pid\": 1, \"eps_z\": 0.0, \"plane\": \"xy\","
                          " \"ids\": [1, 2]}, \"field\": \"eps_z\", \"material\": {\"E\": 210000, \"nu\": 0.3}, \"bounds\": [-0.05, 0.0]}]");
    ASSERT_EQ(v.size(), size_t(1));
    std::string y, why;
    ASSERT_TRUE(variants::opYaml(v[0], -0.02, y, why));
    ASSERT_EQ(y, std::string("base_model: deck_variants_base.k\noutput: deck_variants_out\nmaterial:\n  E: 210000.0\n  nu: 0.3\noperations:\n"
                             "  - type: \"squeeze\"\n    target_pid: 1\n    eps_z: -0.02\n    plane: \"xy\"\n    ids: [1, 2]\n"));
    // 칸이 없으면 끝에 더한다 · 객체 칸은 거절
    const auto w = dvVars("[{\"name\": \"d\", \"param\": \"op\", \"op\": {\"type\": \"indent\", \"shape\": {\"points\": [[0, 0]]}}, \"field\": \"depth\","
                          " \"bounds\": [0.1, 1.0]}]");
    ASSERT_EQ(w.size(), size_t(1));
    ASSERT_FALSE(variants::opYaml(w[0], 0.5, y, why));
    ASSERT_TRUE(why.find("'shape'") != std::string::npos);
    // target 칸은 받지 않는다(그 처리의 칸이 대상을 정한다)
    ASSERT_TRUE(dvProblems("[{\"name\": \"d\", \"param\": \"op\", \"target\": \"pid:1\", \"op\": {\"type\": \"squeeze\"}, \"field\": \"eps_z\","
                           " \"bounds\": [-1, 0]}]").find("target 칸을 빼라") != std::string::npos);
}

TEST(DeckVariants_pyFloatRepr_는_2_의_거듭제곱도_가장_짧은_글이다) {
    // 적대적 검토 12-19 #11 — 「%.*e 를 늘려 가며」 는 비대칭 반올림 구간에서 한 자리 길었다(파이썬 repr 7.120236347223045e-307)
    ASSERT_EQ(variants::pyFloatRepr(7.120236347223045e-307), std::string("7.120236347223045e-307"));
    ASSERT_EQ(variants::pyFloatRepr(9007199254740993.0), std::string("9007199254740992.0"));
}

TEST(DeckVariants_exactReal_은_값_그대로_칸에_들거나_거절한다) {
    std::string s;
    ASSERT_TRUE(variants::exactReal(0.000123456, 10, s));
    ASSERT_EQ(s, std::string("1.23456e-4"));   // 0.00012346 로 반올림하지 않는다(적대적 검토 #9)
    ASSERT_FALSE(variants::exactReal(-0.000123456, 10, s));   // 11 자 꼴뿐 — 「-.00012346」 처럼 값이 바뀌는 글은 쓰지 않는다
    ASSERT_TRUE(variants::exactReal(1.23456e-05, 10, s));
    ASSERT_EQ(s, std::string("1.23456e-5"));
    ASSERT_TRUE(variants::exactReal(0.55, 10, s));
    ASSERT_EQ(s, std::string("      0.55"));
    ASSERT_TRUE(variants::exactReal(2.0, 10, s));
    ASSERT_EQ(s, std::string("        2."));
    ASSERT_TRUE(variants::exactReal(1234570.0, 10, s));
    ASSERT_EQ(s, std::string("  1234570."));
    ASSERT_FALSE(variants::exactReal(1.23456e-15, 10, s));   // 「1.23456e-15」 11 자 — 반올림해 쓰지 않는다
    ASSERT_TRUE(variants::exactReal(1.23456e-15, 20, s));
}
