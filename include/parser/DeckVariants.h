// deck_variants(설계 변수 일괄 덱)의 순수 읽기 — 계약 §7 변수 · 후보 · 값 지문(pyKooCAE 와 같은 셈) · §8 기저 머리 · 일괄 열쇠 · 보고 JSON
#pragma once

#include "parser/CarryoverPlan.h"
#include "util/StrictJson.h"

#include <array>
#include <cstdint>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace KooRemapper {
namespace variants {

// 왜 이 단위가 있나 (2026-12-19 · DF-RL4 + DF-RL5).
//
//   포털 계약 v1.7 §7 · §8 — 설계 변수(morph_basis · deck_param)의 후보 N 개를 덱 N 개로 짓는다(사용자 결정 12-12 「묻는 것 여덟」 4 — 기저 적용과 덱
//   변수는 한 C++ op · 기준 덱 한 번 읽고 후보 N 개 · 번호 그대로 검사 · 같은 품질 관문 · CLI SIF 에서도 같은 op). 덱을 모르는 읽기와 셈만 여기 둔다
//   (덱과 대조하고 고치는 일은 `ModelAssembler::variant*` · 부르기는 `commands/deck_variants.cpp`).
//
// 지키는 것.
//   · 값 지문 = pyKooCAE `Runner/StudyLedger.py` 의 `normalize_values` + `candidate_id` 와 **바이트까지 같은 셈**(계약 §7 v1.6 — StepForge 설계안 id 도
//     같은 셈). 파이썬 float 의 글(repr)까지 따라 쓴다 — 고정 시험 벡터 셋을 단위 시험이 맞댄다
//   · 후보 · 기저 머리는 엄격히 읽는다 — 모르는 칸 · 꼴 밖은 걸린 것 **전부**를 모아 거절한다(이월 계획 리더와 같은 규칙). 변수 정의의 모르는 칸은
//     지나보내고 일괄 열쇠에 넣는다(사용자 결정 12-19 D7 — pyKooCAE 와 같음) · 빠진 꼴별 칸 · 아는 칸의 꼴은 걸린 것 전부를 모아 거절한다
//   · 이름 — `param` 낱말 · 칸 이름 · 보고 칸은 사용자 결정 12-19(VA 물음 1 (가) — 제안 그대로 확정 · 포털 계약 §7 표에 회신)이다

struct Problem {
    std::string kind;     // 기계가 읽는 갈래(variables_schema · candidates_schema · basis_schema …)
    std::string detail;   // 사람이 읽는 까닭
};

// 대상 지목(계약 §7 `target`) — pid:<n> · pids:<n,…> · contact:id:<n> · contact:title:<글> · section:id:<n>
struct Target {
    enum class Kind { None, Pid, Pids, ContactId, ContactTitle, SectionId };
    Kind kind = Kind::None;
    std::vector<long long> ids;   // Pid · Pids · ContactId · SectionId
    std::string title;            // ContactTitle
    std::string text;             // 적힌 그대로
};
// 대상 글을 가른다. 못 가르면 false 와 까닭
bool parseTarget(const std::string& text, Target& out, std::string& why);

enum class VarKind { MorphBasis, DeckParam };

// deck_param 의 낱말(12-19 확정)
enum class Param { None, ShellT, Mat, Move, Rotate, Gap, Friction, AddMass, Op };
const char* paramName(Param p);

struct Variable {
    std::string name;
    VarKind kind = VarKind::DeckParam;
    Param param = Param::None;   // deck_param 만
    std::string paramText, unit;
    Target target;
    bool hasBounds = false;
    double lo = 0, hi = 0;
    bool integer = false;
    bool hasChoices = false;
    std::vector<json::Value> choices;
    bool hasBaseline = false;
    json::Value baseline;
    // deck_param 꼴별 칸(12-19 확정)
    bool hasDirection = false;
    std::array<double, 3> direction{};   // move · gap — 0 이 아닌 벡터(단위로 고쳐 든다)
    bool hasAxis = false, hasPivot = false;
    std::array<double, 3> axis{}, pivot{};
    bool hasOther = false;
    Target other;                        // gap 의 상대 파트
    json::Value op;                      // op — assemble 처리 하나(객체 · type 필수)
    std::string opField;                 // op — 값을 넣을 그 처리의 칸 이름
    bool hasMaterial = false;            // op — assemble 의 material{E, nu}(초기응력을 내는 처리)
    double matE = 0, matNu = 0;
    json::Value raw;                     // 적힌 정의 그대로(일괄 열쇠)
};

// 변수 정의 JSON 배열을 읽는다(계약 §7). 걸린 것을 `problems` 에 **모두** 더하고, 없으면 true
bool parseVariables(const std::string& text, std::vector<Variable>& out, std::vector<Problem>& problems);

// 후보(계약 §7 — {"id"?, "values": {...}, "source"?})
struct Candidate {
    bool hasId = false;
    std::string id, source;
    json::Value values;   // 객체
};
bool parseCandidates(const std::string& text, std::vector<Candidate>& out, std::vector<Problem>& problems);

// 정규화한 값 하나 — 수(정수 · 실수) 또는 고르기 원소(글 · 수)
struct NormValue {
    json::Value v;              // Int · Real · String
    double num() const { return v.type == json::Value::Type::Int ? static_cast<double>(v.i) : v.d; }
};
// pyKooCAE normalize_values 와 같다 — 빠짐 · 모르는 이름 · 경계 밖 · 고르기 밖은 false 와 까닭(그쪽 글을 한국어 그대로 옮겼다)
bool normalizeValues(const std::vector<Variable>& vars, const json::Value& values, std::map<std::string, NormValue>& out, std::string& why);
// 값 지문 — 이름 차례 [[이름, 값], …] 빈칸 없는 JSON(파이썬 json.dumps ensure_ascii=False 꼴)과 그 sha256 앞 12
std::string candidateText(const std::map<std::string, NormValue>& values);
std::string candidateId(const std::map<std::string, NormValue>& values);

// 파이썬 float repr(가장 짧은 되읽힘 · 1e16 이상 · 1e-4 아래는 지수 꼴 · 정수면 `.0`) — 값 지문 · 일괄 열쇠의 수 글
std::string pyFloatRepr(double x);
// 실수를 w 칸 안에 **값 그대로**(되읽으면 같은 double) 쓰는 가장 짧은 글 — 소수 꼴(앞 0 을 뺀 꼴 포함)과 지수 꼴(가수 · 지수를 줄인 꼴)을 견준다.
// 오른쪽 맞춤 w 칸. 어느 꼴도 w 칸에 안 들면 false(값을 반올림해 쓰지 않는다 — 두 지문이 한 덱이 되지 않게)
bool exactReal(double v, int w, std::string& out);
// 파이썬 json.dumps(ensure_ascii=False) 의 글 따옴표
std::string pyJsonQuote(const std::string& s);
// 정렬 키 · 빈칸 없는 JSON(파이썬 json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False) 꼴) — 실수는 pyFloatRepr
std::string canonicalJson(const json::Value& v);

// op 변수 하나를 값 하나로 — assemble 설정 글(맨 위 base_model · output 은 자리 채움 · material · operations 한 줄). 칸 값은 글 · 수 · 불 · 수 · 글의 목록만
// (그 밖 — 객체 · 목록 안 목록 — 은 false 와 까닭). 칸 이름은 `[A-Za-z0-9_]` 만
bool opYaml(const Variable& v, double value, std::string& out, std::string& why);

// ── 기저 머리(계약 §8 — `hwax-morph-basis` v1) ─────────────────────────────
struct BasisHead {
    std::string format, variable, unit, field, baseDeckSha256, key;
    long long version = 0;
    double baseline = 0, delta = 0, nonlinearity = 0;
    double validLo = 0, validHi = 0;
    std::vector<long long> pids;
    std::string deckSha256;                              // deck.sha256
    std::vector<carryover::IncludeEntry> deckIncludes;   // deck.includes
    carryover::FieldHead head;                           // 이진 차례(nodes · bytes · layout) — 이월 변위장 리더를 그대로 쓴다
    std::string fieldSha256;                             // files[] 의 field 줄
    long long fieldBytes = 0;
};
// 머리 JSON 을 읽는다 — 계약 §8 칸 + StepForge 표본의 칸(key · bounds · nodes · layout · nonlinearity_parts · points · op · files). 모르는 칸 거절
bool parseBasisHead(const std::string& text, BasisHead& out, std::vector<Problem>& problems);

// ── 일괄 열쇠 ───────────────────────────────────────────────────────────────
// 출력 꼴 판 — 같은 정의 · 같은 덱이어도 이 op 이 쓰는 덱의 꼴(카드 칸 · 고침 셈)이 바뀌면 올린다(사용자 결정 12-19 Q-e — 바이너리 판이 아니라 꼴이 바뀔
// 때만). 1 = 첫 판(칸 없음) · 2 = *ELEMENT_MASS_PART 를 I8 · F16 으로(D1 — 그 전의 10 칸 질량 카드 덱을 existing 으로 다시 쓰지 않게) ·
// 3 = 옮긴 파트의 기준 형상 줄(*INITIAL_FOAM_REFERENCE_GEOMETRY)이 함께 움직인다(2026-12-25)
constexpr long long kOutputFormat = 3;
struct BasisDigest { std::string variable, headSha256, fieldSha256; };
// sha256(keyJson({"bases": [[변수, 머리 sha256, 이진 sha256], …](변수 차례), "deck": <주 덱 sha256>, "includes": [[상대 경로, sha256], …],
// "output_format": kOutputFormat, "variables": [<정의 그대로 — 모르는 칸 포함>, …](적힌 차례 — D2)})) 앞 12
// files — 덱을 바꾸는 바깥 파일 [변수, 경로, sha256](있을 때만 "files" 칸으로 든다)
// 일괄 열쇠의 글 — canonicalJson 과 같되 값이 정수인 실수는 정수 글(2.0 → 2 · 수 글자 정규화 — 사용자 결정 12-19 D13). 값 지문에는 쓰지 않는다(pyKooCAE 와 같은 셈)
std::string keyJson(const json::Value& v);
std::string batchKey(const std::string& deckSha256, const std::vector<carryover::IncludeEntry>& includes,
                     const std::vector<Variable>& vars, const std::vector<BasisDigest>& bases,
                     const std::vector<std::array<std::string, 3>>& files = {});

// ── 후보 하나의 고침(덱과 대조를 마친 꼴) ───────────────────────────────────
// 기저 하나 — 머리와 읽은 이진
struct Basis {
    BasisHead head;
    carryover::Field field;
    std::string headSha256;
};

// 덱과 대조한 정의(`ModelAssembler::variantPrecheck` 가 한 번 채운다 — 후보마다 다시 재지 않는다)
struct DeckFacts {
    std::map<std::string, int> contactIndex;          // friction 변수 → 주 덱 접촉의 읽은 차례(ct_parseContacts)
    std::map<std::string, std::vector<int>> pids;     // shell_t · move · rotate · gap · add_mass 변수 → 고칠 PID(section:id 면 그 섹션을 쓰는 PID)
    std::map<std::string, std::vector<int>> other;    // gap 변수 → 상대 PID
    std::map<std::string, int> secid;                 // shell_t 변수의 section:id 대상(아니면 없음)
    std::map<std::string, std::map<std::string, int>> matKey;   // mat 변수 → 고르기 글 → 번들 재질 DB 열쇠
    std::string configDir;                            // op 처리 안의 상대 경로(dat_file …)를 푸는 폴더 — 설정 YAML 의 폴더(부르기가 채운다)
    std::vector<Problem> notes;                       // 사전 검사가 남기는 경고(rc 그대로 — 보고 warnings)
    std::vector<std::array<std::string, 3>> keyFiles; // 덱을 바꾸는 바깥 파일 [변수, 경로, sha256](op 칸이 가리키는 dat_file … · mat 의 번들 재질 DB) — 일괄 열쇠에 든다
};

// 정의 차례로 거는 옮김(모프 다음)
struct Geo {
    enum class Kind { Move, Rotate, Gap };
    Kind kind = Kind::Move;
    std::string var;
    std::vector<int> pids, other;
    std::array<double, 3> dir{}, pivot{};   // Move · Gap — 방향(단위) · Rotate — 축(단위)과 피벗
    double amount = 0;                      // Move 거리 · Rotate 각(도) · Gap 목표 간격
};
struct Edits {
    std::map<int, std::array<double, 3>> morph;   // 절점 → 기저 변위의 합(Σ (값 − 기준) / Δ × 변위장)
    std::vector<std::string> morphVars;
    std::vector<Geo> geo;
    struct ShellT { std::string var; std::vector<int> pids; int secid = 0; double t = 0; };
    std::vector<ShellT> shellT;
    struct Friction { std::string var; int contact = -1; double fs = 0; };
    std::vector<Friction> friction;
    struct Mass { std::string var; int pid = 0; double mass = 0; };
    std::vector<Mass> mass;
    struct Mat { std::string var; std::vector<int> pids; int dbKey = 0; std::string name; };
    std::vector<Mat> mat;
    struct Op { std::string var, field, yaml, configDir; double value = 0; };
    std::vector<Op> op;
};
// 값 → 고침. morph_basis 값이 기저의 valid 밖이면 false 와 까닭(그 후보만 거절)
bool buildEdits(const std::vector<Variable>& vars, const DeckFacts& facts, const std::map<std::string, const Basis*>& bases,
                const std::map<std::string, NormValue>& values, Edits& out, std::string& why);

// 후보 하나의 결과(적용 · 대조가 채운다)
struct Outcome {
    long long nodesMoved = 0;
    double maxDisp = 0;
    long long checked = 0, inverted = 0, flipped = 0;   // 품질 관문 — 옮긴 절점에 닿는 요소 · 새로 뒤집힌 솔리드 · 법선이 뒤집힌 셸
    bool hasRatio = false;
    double minRatio = 0;                                 // min_ratio — 닿는 요소의 모서리 사면체 부피 뒤 ÷ 앞 가장 작은 몫(셸은 법선 몫 · 0.2 아래면 거절 — 결정 12-19)
    std::vector<std::string> changes;                    // 사람이 읽는 한 줄씩(변수마다)
    std::string why;                                     // 거절 까닭(한 줄)
    // 쓴 덱과 대조할 기대(적용이 채운다)
    std::map<int, std::array<double, 3>> expectPos;     // 옮긴 절점 → 새 자리
    std::map<int, double> expectShellT;                  // SECID → 셸 두께(쓴 글자를 되읽은 값)
    std::map<int, int> expectPartSec;                    // 섹션 사본으로 옮긴 PID → 새 SECID
    std::map<int, double> expectFs;                      // 접촉 차례 → FS(쓴 글자를 되읽은 값)
    std::map<int, double> expectMass;                    // PID → ADDMASS(쓴 글자를 되읽은 값)
    std::map<int, int> expectPartMid;                    // 재질을 바꾼 PID → 새 MID
    std::set<int> baseDanglingMids;                      // 고치기 전부터 파트가 가리키나 정의가 없던 MID(재질 대조에서 뺀다)
    long long cornerOnly = 0;                            // 중간절점이 옮겨졌으나 코너로만 잰 2차 요소 수
    long long flat = 0;                                  // 옮긴 코너에 닿는데 처음부터 납작한(부피 0) 요소 수 — 셈 밖에서 빼고 수만 싣는다(사용자 결정 12-19 물음 6 · 칸 이름 가칭)
};

}  // namespace variants
}  // namespace KooRemapper
