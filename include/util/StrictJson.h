// 엄격한 JSON 리더 — 계약 파일(StepForge 조각 대응표 등)을 읽는다. 문법 밖의 꼴은 말하고 거절한다
#pragma once

#include <string>
#include <utility>
#include <vector>

namespace KooRemapper {
namespace json {

// 왜 따로 두나 (2026-10-16). matdb 의 `md_parseJson` 은 너그럽다 — `\uXXXX` 를 풀지 않고, 잘못된 꼴을 말없이
// 넘긴다. 재질 DB 에는 그것이 맞았을지 몰라도(옮기지 않는다 — 동작이 바뀐다) 계약 파일은 「모르는 칸은
// 거절한다」고 저쪽에 약속했다. 그 약속은 문법부터 엄격해야 지킬 수 있다.
struct Value {
    enum class Type { Null, Bool, Int, Real, String, Array, Object };
    Type type = Type::Null;
    bool b = false;
    long long i = 0;        // Int — 소수점·지수가 없는 정수(int64 안)
    double d = 0;           // Real
    std::string s;          // String(UTF-8)
    std::vector<Value> arr;
    std::vector<std::pair<std::string, Value>> obj;   // 적힌 차례 그대로

    const Value* get(const std::string& key) const;
    bool isNull() const { return type == Type::Null; }
};

// 성공하면 true. 실패하면 err 에 「몇째 바이트에서 무엇이」를 적는다.
// 거절 — 꼬리 쓰레기 · 한 객체 안의 같은 키 · 잘못된 이스케이프 · 문자열 안의 제어 문자 · JSON 문법 밖의 수
// (앞 0 · `+` · `.5` · `1.`) · int64 를 넘는 정수 · 짝이 맞지 않는 서로게이트 `\u` · 깊이 64 초과.
bool parse(const std::string& text, Value& out, std::string& err);

// 맨 앞 UTF-8 BOM(EF BB BF — 윈도우 메모장이 붙인다)을 뗀다. 뗐으면 true — 부르는 쪽이 `bomWarning` 한 줄을 낸다(2026-12-03 · B12).
// 대응표(id_floor · cad_solid_merge_to_deck) · range_diff · 재질 DB 가 읽기 전에 부른다 — 예전엔 0째 바이트에서 「값이 아니다」 로
// 거절했고(재질 DB 는 「Cannot load database」) 까닭 글이 BOM 을 말하지 않았다.
// apply_carryover_plan 의 조각(.k)도 이것으로 뗀다(2026-12-03 D15 사용자 결정 「떼고 경고로 받는다」).
// ⚠ `parse` 는 BOM 을 떼지 않는다 — apply_carryover_plan 의 계획(plan.json)은 거절 그대로다(정하지 않았다)
bool stripBom(std::string& text);

// `stripBom` 이 뗀 뒤 내는 경고 글 — 파일 이름을 댄다
std::string bomWarning(const std::string& path);

// 문자열을 JSON 문자열 글자(따옴표 포함)로 — `"` `\` 와 제어 문자(< 0x20)만 이스케이프하고 UTF-8 은 그대로 둔다
// (대응표 쓰기 `fragment::toJson` 과 `id_floor` 가 같이 쓴다).
std::string quote(const std::string& s);

}  // namespace json
}  // namespace KooRemapper
