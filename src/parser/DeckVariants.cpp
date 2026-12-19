// deck_variants 의 순수 읽기 — 변수 정의 · 후보 · 값 정규화와 지문(pyKooCAE 와 같은 셈) · 기저 머리 · 일괄 열쇠
#include "parser/DeckVariants.h"

#include "util/Sha256.h"

#include <algorithm>
#include <cctype>
#include <charconv>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>

namespace KooRemapper {
namespace variants {
namespace {

using json::Value;
using VT = Value::Type;

bool isHex64(const std::string& s) {
    if (s.size() != 64) return false;
    for (char c : s)
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    return true;
}

// 변수 이름 — pyKooCAE NAME_RE `^[a-z0-9_]{1,40}$`
bool nameOk(const std::string& n) {
    if (n.empty() || n.size() > 40) return false;
    for (char c : n)
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_')) return false;
    return true;
}

// 동반 파일 이름 — 머리 폴더 바로 아래의 맨 이름만(이월 계획 리더의 plainName 과 같은 규칙)
bool plainName(const std::string& n) {
    if (n.empty() || n == "." || n == "..") return false;
    for (char c : n)
        if (c == '/' || c == '\\' || c == '\0' || c == ':') return false;
    return true;
}

bool isNum(const Value& v) { return v.type == VT::Int || (v.type == VT::Real && std::isfinite(v.d)); }
double numOf(const Value& v) { return v.type == VT::Int ? static_cast<double>(v.i) : v.d; }

// 파이썬 `==` — 수끼리는 값으로(1 == 1.0), 글끼리는 글자로, 나머지는 다르다(불은 부르는 쪽이 미리 뺀다)
bool pyEq(const Value& a, const Value& b) {
    if (isNum(a) && isNum(b)) {
        if (a.type == VT::Int && b.type == VT::Int) return a.i == b.i;
        return numOf(a) == numOf(b);
    }
    if (a.type == VT::String && b.type == VT::String) return a.s == b.s;
    return false;
}

// 걸린 것을 모으며 읽는다(이월 계획 리더와 같은 꼴 — 틀린 칸 하나가 나머지 칸을 가리지 않게)
class Reader {
public:
    Reader(std::vector<Problem>& out, const char* kind) : out_(out), kind_(kind) {}
    size_t count() const { return out_.size(); }
    void bad(const std::string& where, const std::string& what) { out_.push_back({kind_, where + " — " + what}); }
    // 객체인가 · 칸이 표대로인가(모르는 칸 · 빠진 칸을 이름으로). allowUnknown — 모르는 칸을 지나보낸다(변수 정의 — 사용자 결정 12-19 D7)
    bool keys(const Value& v, const std::string& where, const std::vector<const char*>& required, const std::vector<const char*>& optional,
              bool allowUnknown = false) {
        if (v.type != VT::Object) { bad(where, "객체가 아니다"); return false; }
        for (const auto& kv : v.obj) {
            if (allowUnknown) break;
            bool known = false;
            for (const char* r : required) known = known || kv.first == r;
            for (const char* o : optional) known = known || kv.first == o;
            if (!known) bad(where, "모르는 칸 '" + kv.first + "'");
        }
        for (const char* r : required)
            if (!v.get(r)) bad(where, "칸 '" + std::string(r) + "' 가 없다");
        return true;
    }
    bool str(const Value* v, const std::string& where, std::string& out) {
        if (!v) return false;
        if (v->type != VT::String) { bad(where, "문자열이 아니다"); return false; }
        out = v->s;
        return true;
    }
    bool number(const Value* v, const std::string& where, double& out) {
        if (!v) return false;
        if (!isNum(*v)) { bad(where, "수가 아니다"); return false; }
        out = numOf(*v);
        return true;
    }
    bool integer(const Value* v, const std::string& where, long long minValue, long long& out) {
        if (!v) return false;
        if (v->type != VT::Int) { bad(where, "정수가 아니다"); return false; }
        if (v->i < minValue) { bad(where, std::to_string(minValue) + " 보다 작다(" + std::to_string(v->i) + ")"); return false; }
        out = v->i;
        return true;
    }
    bool vec3(const Value* v, const std::string& where, std::array<double, 3>& out) {
        if (!v) return false;
        if (v->type != VT::Array || v->arr.size() != 3) { bad(where, "수 셋의 배열이 아니다"); return false; }
        bool ok = true;
        for (size_t k = 0; k < 3; ++k)
            if (!number(&v->arr[k], where + "[" + std::to_string(k) + "]", out[k])) ok = false;
        return ok;
    }
    bool pair(const Value* v, const std::string& where, double& lo, double& hi) {
        if (!v) return false;
        if (v->type != VT::Array || v->arr.size() != 2) { bad(where, "[아래, 위] 수 둘이 아니다"); return false; }
        const bool a = number(&v->arr[0], where + "[0]", lo), b = number(&v->arr[1], where + "[1]", hi);
        return a && b;
    }

private:
    std::vector<Problem>& out_;
    const char* kind_;
};

bool parseUnsigned(const std::string& s, long long& v) {
    if (s.empty() || s.size() > 18) return false;
    for (char c : s)
        if (c < '0' || c > '9') return false;
    v = std::strtoll(s.c_str(), nullptr, 10);
    return v > 0;
}

// 꼴마다 받는 대상 · 더 받는 칸
struct ParamSpec {
    Param p;
    const char* name;
    std::vector<Target::Kind> targets;
    std::vector<const char*> extra;      // 꼭 있어야 하는 꼴별 칸
    bool choices;                        // 고르기 변수(true) · 수 변수(false)
};
const std::vector<ParamSpec>& paramSpecs() {
    using K = Target::Kind;
    static const std::vector<ParamSpec> t = {
        {Param::ShellT, "shell_t", {K::Pid, K::Pids, K::SectionId}, {}, false},
        {Param::Mat, "mat", {K::Pid, K::Pids}, {}, true},
        {Param::Move, "move", {K::Pid, K::Pids}, {"direction"}, false},
        {Param::Rotate, "rotate", {K::Pid, K::Pids}, {"axis", "pivot"}, false},
        {Param::Gap, "gap", {K::Pid, K::Pids}, {"other", "direction"}, false},
        {Param::Friction, "friction", {K::ContactId, K::ContactTitle}, {}, false},
        {Param::AddMass, "add_mass", {K::Pid}, {}, false},
        {Param::Op, "op", {}, {"op", "field"}, false},   // 대상은 그 처리의 칸(target_pid …)이 정한다 — target 칸을 받지 않는다
    };
    return t;
}

const char* targetKindName(Target::Kind k) {
    switch (k) {
        case Target::Kind::Pid: return "pid:<n>";
        case Target::Kind::Pids: return "pids:<n,…>";
        case Target::Kind::ContactId: return "contact:id:<n>";
        case Target::Kind::ContactTitle: return "contact:title:<글>";
        case Target::Kind::SectionId: return "section:id:<n>";
        case Target::Kind::None: break;
    }
    return "?";
}

// 가장 짧은 되읽힘 글자(유효숫자)와 소수점 자리 — 파이썬 repr 이 쓰는 _Py_dg_dtoa(mode 0)와 같은 수열을 낸다. std::to_chars(정밀도 없음)는 가장 짧은
// 되읽힘을 표준이 정한다(2 의 거듭제곱의 비대칭 반올림 구간까지 — 예전 「%.*e 를 늘려 가며」 는 거기서 한 자리 길었다 · 적대적 검토 12-19 #11)
void shortestDigits(double x, std::string& digits, int& decpt) {
    char buf[64];
    const auto r = std::to_chars(buf, buf + sizeof(buf) - 1, x, std::chars_format::scientific);
    *r.ptr = '\0';
    // buf — [-]d[.ddd]e±XX
    const char* s = buf;
    if (*s == '-') ++s;
    digits.clear();
    for (; *s && *s != 'e'; ++s)
        if (*s >= '0' && *s <= '9') digits += *s;
    const int e = (*s == 'e') ? std::atoi(s + 1) : 0;
    while (digits.size() > 1 && digits.back() == '0') digits.pop_back();
    decpt = e + 1;
}

}  // namespace

const char* paramName(Param p) {
    for (const auto& s : paramSpecs())
        if (s.p == p) return s.name;
    return "?";
}

bool parseTarget(const std::string& text, Target& out, std::string& why) {
    out = Target{};
    out.text = text;
    auto ids = [&](const std::string& body, bool many) {
        std::vector<long long> v;
        size_t a = 0;
        while (true) {
            const size_t c = body.find(',', a);
            std::string tok = body.substr(a, c == std::string::npos ? std::string::npos : c - a);
            while (!tok.empty() && tok.front() == ' ') tok.erase(tok.begin());
            while (!tok.empty() && tok.back() == ' ') tok.pop_back();
            long long n = 0;
            if (!parseUnsigned(tok, n)) { why = "'" + tok + "' 는 양의 정수가 아니다"; return false; }
            v.push_back(n);
            if (c == std::string::npos) break;
            a = c + 1;
        }
        if (!many && v.size() != 1) { why = "번호 하나만 받는다"; return false; }
        std::set<long long> u(v.begin(), v.end());
        if (u.size() != v.size()) { why = "같은 번호가 두 번 있다"; return false; }
        out.ids = v;
        return true;
    };
    if (text.rfind("pid:", 0) == 0) { out.kind = Target::Kind::Pid; return ids(text.substr(4), false); }
    if (text.rfind("pids:", 0) == 0) { out.kind = Target::Kind::Pids; return ids(text.substr(5), true); }
    if (text.rfind("contact:id:", 0) == 0) { out.kind = Target::Kind::ContactId; return ids(text.substr(11), false); }
    if (text.rfind("section:id:", 0) == 0) { out.kind = Target::Kind::SectionId; return ids(text.substr(11), false); }
    if (text.rfind("contact:title:", 0) == 0) {
        out.kind = Target::Kind::ContactTitle;
        out.title = text.substr(14);
        if (out.title.empty()) { why = "제목이 비었다"; return false; }
        return true;
    }
    why = "pid:<n> · pids:<n,…> · contact:id:<n> · contact:title:<글> · section:id:<n> 가운데 하나가 아니다";
    return false;
}

bool parseVariables(const std::string& text, std::vector<Variable>& out, std::vector<Problem>& problems) {
    out.clear();
    const size_t before = problems.size();
    Reader r(problems, "variables_schema");
    Value root;
    std::string jerr;
    if (!json::parse(text, root, jerr)) { problems.push_back({"variables_json", "JSON 이 아니다 — " + jerr}); return false; }
    if (root.type != VT::Array) { r.bad("variables", "배열이 아니다(계약 §7 변수 정의 목록)"); return false; }
    if (root.arr.empty()) { r.bad("variables", "변수가 하나도 없다"); return false; }
    std::set<std::string> names;
    for (size_t k = 0; k < root.arr.size(); ++k) {
        const Value& v = root.arr[k];
        std::string where = "variables[" + std::to_string(k) + "]";
        if (v.type != VT::Object) { r.bad(where, "객체가 아니다"); continue; }
        Variable var;
        var.raw = v;
        std::string name;
        if (r.str(v.get("name"), where + ".name", name)) {
            if (!nameOk(name)) r.bad(where + ".name", "'" + name + "' 이 [a-z0-9_]{1,40} 꼴이 아니다");
            else if (!names.insert(name).second) r.bad(where + ".name", "'" + name + "' 가 두 번 있다");
            else where = "변수 " + name;
        } else if (!v.get("name")) {
            r.bad(where, "칸 'name' 이 없다");
        }
        var.name = name;
        std::string kind = "deck_param";   // pyKooCAE 처럼 없으면 deck_param
        if (const Value* kv = v.get("kind")) r.str(kv, where + ".kind", kind);
        if (kind == "morph_basis") var.kind = VarKind::MorphBasis;
        else if (kind == "deck_param") var.kind = VarKind::DeckParam;
        else if (kind == "cad_op") {
            r.bad(where + ".kind", "cad_op 는 StepForge 가 설계안으로 짓는다 — 그 설계안의 덱을 model 로 주고 이 목록과 후보 값에서 cad_op 변수를 빼라");
            continue;
        } else {
            r.bad(where + ".kind", "'" + kind + "' — morph_basis · deck_param 만 받는다");
            continue;
        }
        // 칸 표 — 공통(pyKooCAE VAR_KEYS + 계약 칸 part · address · delta) + 꼴별. 모르는 칸(title · label …)은 지나보내고 일괄 열쇠에 든다(사용자 결정
        // 12-19 D7 「deck_variants 는 모르는 칸을 지나보내고 일괄 열쇠에 넣는다 · unit null 도 받는다(io_draft 문장 · pyKooCAE 와 같음).」) — 빠진 꼴별 칸 ·
        // 아는 칸의 꼴은 그대로 본다
        std::vector<const char*> optional = {"name", "owner", "kind", "target", "param", "unit", "bounds", "choices", "baseline",
                                             "integer", "part", "address", "delta"};
        const ParamSpec* spec = nullptr;
        std::vector<const char*> required;   // 꼴별 칸 — 그 꼴이면 꼭 있어야 한다
        if (var.kind == VarKind::DeckParam) {
            std::string ptext;
            if (r.str(v.get("param"), where + ".param", ptext)) {
                for (const auto& s : paramSpecs())
                    if (ptext == s.name) spec = &s;
                if (!spec) {
                    std::string all;
                    for (const auto& s : paramSpecs()) all += (all.empty() ? "" : " · ") + std::string(s.name);
                    r.bad(where + ".param", "'" + ptext + "' — " + all + " 가운데 하나");
                }
            } else if (!v.get("param")) {
                r.bad(where, "deck_param 은 칸 'param' 이 있어야 한다");
            }
            var.paramText = ptext;
            if (spec) {
                var.param = spec->p;
                required = spec->extra;
                if (spec->p == Param::Op) optional.push_back("material");
            }
        }
        r.keys(v, where, required, optional, true);
        if (var.kind == VarKind::DeckParam && !spec) continue;
        if (const Value* u = v.get("unit"); u && !u->isNull()) r.str(u, where + ".unit", var.unit);   // null — 단위 없음(pyKooCAE 와 같음)
        // 대상
        if (const Value* t = v.get("target")) {
            std::string tt, why;
            if (r.str(t, where + ".target", tt)) {
                if (!parseTarget(tt, var.target, why)) {
                    if (var.kind == VarKind::DeckParam) r.bad(where + ".target", "'" + tt + "' — " + why);
                    else var.target = Target{};   // morph_basis 의 대상은 보이는 이름표(피처 주소 rib#1 …) — 읽지 않는다
                }
            }
        } else if (var.kind == VarKind::DeckParam && var.param != Param::Op) {
            r.bad(where, "deck_param 은 칸 'target' 이 있어야 한다");
        }
        if (var.param == Param::Op && v.get("target")) r.bad(where + ".target", "op 의 대상은 그 처리의 칸(target_pid …)이 정한다 — target 칸을 빼라");
        if (spec && var.target.kind != Target::Kind::None &&
            std::find(spec->targets.begin(), spec->targets.end(), var.target.kind) == spec->targets.end()) {
            std::string all;
            for (auto k : spec->targets) all += (all.empty() ? "" : " · ") + std::string(targetKindName(k));
            r.bad(where + ".target", "'" + var.target.text + "' — " + spec->name + " 는 " + all + " 만 받는다");
        }
        // bounds | choices — 하나만(pyKooCAE _variable)
        const Value* b = v.get("bounds");
        const Value* c = v.get("choices");
        if ((b != nullptr) == (c != nullptr)) {
            r.bad(where, "bounds(수) 와 choices(고르기) 가운데 하나만");
            continue;
        }
        const bool wantChoices = var.kind == VarKind::DeckParam && spec && spec->choices;
        if (c) {
            if (!wantChoices) {
                r.bad(where + ".choices", var.kind == VarKind::MorphBasis ? "morph_basis 는 수 변수다(bounds)"
                                                                          : std::string(spec ? spec->name : "?") + " 는 수 변수다(bounds)");
                continue;
            }
            if (c->type != VT::Array || c->arr.size() < 2) { r.bad(where + ".choices", "글 · 수 둘 이상의 목록이 아니다"); continue; }
            std::set<std::string> seen;
            bool ok = true;
            for (size_t i = 0; i < c->arr.size(); ++i) {
                const Value& e = c->arr[i];
                const bool numOk = isNum(e);
                if (!(e.type == VT::String || numOk)) { r.bad(where + ".choices[" + std::to_string(i) + "]", "글 · 수가 아니다"); ok = false; continue; }
                if (var.param == Param::Mat && e.type != VT::String) {
                    r.bad(where + ".choices[" + std::to_string(i) + "]", "mat 의 고르기는 재질 DB 의 이름(글)이다");
                    ok = false;
                }
                if (!seen.insert(canonicalJson(e)).second) { r.bad(where + ".choices", "같은 값이 있다"); ok = false; }
            }
            if (!ok) continue;
            var.hasChoices = true;
            var.choices = c->arr;
            if (const Value* bl = v.get("baseline")) {
                bool in = false;
                for (const auto& e : var.choices) in = in || pyEq(e, *bl);
                if (!in || bl->type == VT::Bool) r.bad(where + ".baseline", "choices 밖이다");
                else { var.hasBaseline = true; var.baseline = *bl; }
            }
        } else {
            if (wantChoices) { r.bad(where + ".bounds", std::string(spec->name) + " 는 고르기 변수다(choices)"); continue; }
            double lo = 0, hi = 0;
            if (!r.pair(b, where + ".bounds", lo, hi)) continue;
            if (const Value* iv = v.get("integer")) {
                if (iv->type != VT::Bool) { r.bad(where + ".integer", "true|false 가 아니다"); continue; }
                var.integer = iv->b;
            }
            if (var.integer) { lo = std::ceil(lo); hi = std::floor(hi); }
            if (!(lo < hi)) { r.bad(where + ".bounds", "아래 " + pyFloatRepr(lo) + " < 위 " + pyFloatRepr(hi) + " 여야 한다"); continue; }
            var.hasBounds = true;
            var.lo = lo;
            var.hi = hi;
            if (const Value* bl = v.get("baseline")) {
                if (!isNum(*bl) || numOf(*bl) < lo || numOf(*bl) > hi) r.bad(where + ".baseline", "경계 밖이거나 수가 아니다");
                else { var.hasBaseline = true; var.baseline = *bl; }
            }
            // 꼴마다 값의 뜻이 서는 범위(Vol_I) — 넘으면 정의째 거절한다
            switch (var.param) {
                case Param::ShellT:
                    if (lo <= 0) r.bad(where + ".bounds", "셸 두께는 0 보다 커야 한다(아래 " + pyFloatRepr(lo) + ")");
                    break;
                case Param::Gap:
                    if (lo < 0) r.bad(where + ".bounds", "목표 간격은 0 이상이다(0 = 맞대기 · 아래 " + pyFloatRepr(lo) + ")");
                    break;
                case Param::Friction:
                    // Vol_I *CONTACT Card 2 FS — 음수(-1 파트 마찰 · -2 마찰 표)와 2(압력 · 속도 표)는 다른 뜻이다
                    if (lo < 0 || hi >= 2) r.bad(where + ".bounds", "FS 는 0 이상 2 미만만 받는다(Vol_I — FS 2 는 표 뜻 · 음수는 파트 마찰 · 마찰 표)");
                    break;
                case Param::AddMass:
                    if (lo < 0) r.bad(where + ".bounds", "더할 질량은 0 이상이다(아래 " + pyFloatRepr(lo) + ")");
                    break;
                default:
                    break;
            }
        }
        // 꼴별 칸
        if (var.param == Param::Move || var.param == Param::Gap) {
            if (r.vec3(v.get("direction"), where + ".direction", var.direction)) {
                const double n = std::sqrt(var.direction[0] * var.direction[0] + var.direction[1] * var.direction[1] + var.direction[2] * var.direction[2]);
                if (!(n > 1e-12)) r.bad(where + ".direction", "0 벡터다");
                else { for (auto& x : var.direction) x /= n; var.hasDirection = true; }
            }
        }
        if (var.param == Param::Rotate) {
            if (r.vec3(v.get("axis"), where + ".axis", var.axis)) {
                const double n = std::sqrt(var.axis[0] * var.axis[0] + var.axis[1] * var.axis[1] + var.axis[2] * var.axis[2]);
                if (!(n > 1e-12)) r.bad(where + ".axis", "0 벡터다");
                else { for (auto& x : var.axis) x /= n; var.hasAxis = true; }
            }
            if (r.vec3(v.get("pivot"), where + ".pivot", var.pivot)) var.hasPivot = true;
        }
        if (var.param == Param::Op) {
            if (const Value* o = v.get("op")) {
                std::string type;
                if (o->type != VT::Object) r.bad(where + ".op", "객체가 아니다(assemble 처리 하나 — type 필수)");
                else if (!o->get("type") || !r.str(o->get("type"), where + ".op.type", type)) {
                    if (!o->get("type")) r.bad(where + ".op", "칸 'type' 이 없다");
                } else var.op = *o;
            }
            if (r.str(v.get("field"), where + ".field", var.opField)) {
                bool okName = !var.opField.empty() && var.opField != "type";
                for (char ch : var.opField) okName = okName && (std::isalnum(static_cast<unsigned char>(ch)) || ch == '_');
                if (!okName) r.bad(where + ".field", "'" + var.opField + "' — 처리의 수 칸 이름([A-Za-z0-9_] · type 아님)이 아니다");
            }
            if (const Value* m = v.get("material")) {
                if (r.keys(*m, where + ".material", {"E", "nu"}, {}) && r.number(m->get("E"), where + ".material.E", var.matE) &&
                    r.number(m->get("nu"), where + ".material.nu", var.matNu))
                    var.hasMaterial = true;
            }
        }
        if (var.param == Param::Gap) {
            std::string ot, why;
            if (r.str(v.get("other"), where + ".other", ot)) {
                if (!parseTarget(ot, var.other, why)) r.bad(where + ".other", "'" + ot + "' — " + why);
                else if (var.other.kind != Target::Kind::Pid && var.other.kind != Target::Kind::Pids)
                    r.bad(where + ".other", "'" + ot + "' — 상대 파트는 pid:<n> · pids:<n,…> 만 받는다");
                else {
                    var.hasOther = true;
                    for (long long a : var.target.ids)
                        for (long long o : var.other.ids)
                            if (a == o) r.bad(where + ".other", "PID " + std::to_string(a) + " 가 옮길 쪽과 상대 쪽에 함께 있다");
                }
            }
        }
        out.push_back(std::move(var));
    }
    // 같은 꼴 · 같은 대상을 두 변수가 고치면 뜻이 갈린다 — 두께 · 재질 · 마찰 · 질량(옮김 셋은 정의 차례로 겹쳐 적용한다)
    for (size_t a = 0; a < out.size(); ++a)
        for (size_t b = a + 1; b < out.size(); ++b) {
            const Variable& x = out[a];
            const Variable& y = out[b];
            if (x.kind != VarKind::DeckParam || x.param != y.param || y.kind != VarKind::DeckParam) continue;
            if (x.param == Param::Move || x.param == Param::Rotate || x.param == Param::Gap) continue;
            bool clash = false;
            if (x.target.kind == Target::Kind::ContactTitle || y.target.kind == Target::Kind::ContactTitle)
                clash = x.target.text == y.target.text;
            else if ((x.target.kind == Target::Kind::SectionId) == (y.target.kind == Target::Kind::SectionId))
                for (long long i : x.target.ids)
                    for (long long j : y.target.ids) clash = clash || i == j;
            if (clash)
                problems.push_back({"variables_schema", "변수 " + x.name + " 와 " + y.name + " 가 같은 대상(" + x.target.text + " · " + y.target.text +
                                                            ")의 " + paramName(x.param) + " 를 고친다 — 하나만 두라"});
        }
    return problems.size() == before;
}

bool parseCandidates(const std::string& text, std::vector<Candidate>& out, std::vector<Problem>& problems) {
    out.clear();
    const size_t before = problems.size();
    Reader r(problems, "candidates_schema");
    Value root;
    std::string jerr;
    if (!json::parse(text, root, jerr)) { problems.push_back({"candidates_json", "JSON 이 아니다 — " + jerr}); return false; }
    if (root.type != VT::Array) { r.bad("candidates", "배열이 아니다(계약 §7 후보 목록)"); return false; }
    if (root.arr.empty()) { r.bad("candidates", "후보가 하나도 없다"); return false; }
    for (size_t k = 0; k < root.arr.size(); ++k) {
        const Value& v = root.arr[k];
        const std::string where = "candidates[" + std::to_string(k) + "]";
        if (!r.keys(v, where, {"values"}, {"id", "source"})) continue;
        Candidate c;
        if (const Value* id = v.get("id")) {
            if (id->type == VT::String) { c.hasId = true; c.id = id->s; }
            else if (id->type != VT::Null) r.bad(where + ".id", "문자열이 아니다");
        }
        if (const Value* s = v.get("source")) {
            if (s->type == VT::String) c.source = s->s;
            else if (s->type != VT::Null) r.bad(where + ".source", "문자열이 아니다");
        }
        if (const Value* vals = v.get("values")) {
            if (vals->type != VT::Object) r.bad(where + ".values", "객체가 아니다({변수 이름: 값})");
            else c.values = *vals;
        }
        out.push_back(std::move(c));
    }
    return problems.size() == before;
}

bool normalizeValues(const std::vector<Variable>& vars, const json::Value& values, std::map<std::string, NormValue>& out, std::string& why) {
    out.clear();
    if (values.type != VT::Object) { why = "values 는 {변수 이름: 값} 이어야 한다"; return false; }
    std::string missing, extra;
    for (const auto& v : vars)
        if (!values.get(v.name)) missing += (missing.empty() ? "" : ", ") + v.name;
    for (const auto& kv : values.obj) {
        bool known = false;
        for (const auto& v : vars) known = known || v.name == kv.first;
        if (!known) extra += (extra.empty() ? "" : ", ") + kv.first;
    }
    if (!missing.empty()) { why = "변수 값이 빠졌다: " + missing; return false; }
    if (!extra.empty()) { why = "모르는 변수: " + extra; return false; }
    for (const auto& v : vars) {
        const json::Value& x = *values.get(v.name);
        NormValue nv;
        if (v.hasChoices) {
            const json::Value* hit = nullptr;
            if (x.type != VT::Bool)
                for (const auto& c : v.choices)
                    if (pyEq(c, x)) { hit = &c; break; }
            if (!hit) { why = v.name + "=" + canonicalJson(x) + " 가 고르기 " + canonicalJson([&] { json::Value a; a.type = VT::Array; a.arr = v.choices; return a; }()) + " 밖이다"; return false; }
            nv.v = *hit;
            out[v.name] = nv;
            continue;
        }
        if (!isNum(x)) { why = v.name + "=" + canonicalJson(x) + " 는 수가 아니다"; return false; }
        const double xd = numOf(x);
        if (v.integer) {
            const double f = std::floor(xd + 0.5);
            if (!(f >= v.lo && f <= v.hi) || std::fabs(f) > 9.0e15) {
                why = v.name + "=" + canonicalJson(x) + " 가 경계 [" + pyFloatRepr(v.lo) + ", " + pyFloatRepr(v.hi) + "] 밖이다";
                return false;
            }
            nv.v.type = VT::Int;
            nv.v.i = static_cast<long long>(f);
        } else {
            char buf[64];
            std::snprintf(buf, sizeof buf, "%.6g", xd);
            double xf = std::strtod(buf, nullptr) + 0.0;   // + 0.0 — -0.0 을 0.0 으로(같은 값 = 같은 id)
            const double tol = 1e-9 * std::max(1.0, std::fabs(v.hi - v.lo));
            if (xf < v.lo - tol || xf > v.hi + tol) {
                why = v.name + "=" + canonicalJson(x) + " 가 경계 [" + pyFloatRepr(v.lo) + ", " + pyFloatRepr(v.hi) + "] 밖이다";
                return false;
            }
            xf = std::min(std::max(xf, v.lo), v.hi);
            nv.v.type = VT::Real;
            nv.v.d = xf;
        }
        out[v.name] = nv;
    }
    return true;
}

std::string candidateText(const std::map<std::string, NormValue>& values) {
    std::string s = "[";
    bool first = true;
    for (const auto& kv : values) {   // std::map — 이름의 바이트 차례 = 파이썬 sorted(코드 포인트 차례 · UTF-8 은 같다)
        s += (first ? "" : ",") + std::string("[") + pyJsonQuote(kv.first) + "," + canonicalJson(kv.second.v) + "]";
        first = false;
    }
    return s + "]";
}

std::string candidateId(const std::map<std::string, NormValue>& values) { return util::sha256Hex(candidateText(values)).substr(0, 12); }

std::string pyFloatRepr(double x) {
    if (std::isnan(x)) return "NaN";
    if (std::isinf(x)) return x > 0 ? "Infinity" : "-Infinity";
    if (x == 0) return std::signbit(x) ? "-0.0" : "0.0";
    std::string digits;
    int decpt = 0;
    shortestDigits(x, digits, decpt);
    std::string s = x < 0 ? "-" : "";
    const int n = static_cast<int>(digits.size());
    if (decpt <= -4 || decpt > 16) {
        s += digits[0];
        if (n > 1) s += "." + digits.substr(1);
        const int e = decpt - 1;
        char eb[16];
        std::snprintf(eb, sizeof eb, "e%c%02d", e < 0 ? '-' : '+', e < 0 ? -e : e);
        return s + eb;
    }
    if (decpt <= 0) return s + "0." + std::string(static_cast<size_t>(-decpt), '0') + digits;
    if (decpt >= n) return s + digits + std::string(static_cast<size_t>(decpt - n), '0') + ".0";
    return s + digits.substr(0, static_cast<size_t>(decpt)) + "." + digits.substr(static_cast<size_t>(decpt));
}

bool exactReal(double v, int w, std::string& out) {
    if (!std::isfinite(v)) return false;
    std::vector<std::string> cand;
    if (v == 0) {
        cand.push_back("0.0");
        cand.push_back("0.");
    } else {
        std::string d;
        int decpt = 0;
        shortestDigits(v, d, decpt);
        const std::string sg = v < 0 ? "-" : "";
        const int n = static_cast<int>(d.size());
        // 고르는 차례 — 소수 꼴(0.55 · 12.5 · 1234570.) → 지수 꼴(1.23456e-4) → 앞 0 을 뺀 소수(.000123456) → .ddd 지수(.123456e-3)
        std::string fixed0, fixedNo0;
        if (decpt <= 0) {
            const std::string frac = std::string(static_cast<size_t>(-decpt), '0') + d;
            fixed0 = sg + "0." + frac;
            fixedNo0 = sg + "." + frac;
        } else if (decpt < n) {
            fixed0 = sg + d.substr(0, static_cast<size_t>(decpt)) + "." + d.substr(static_cast<size_t>(decpt));
        } else {
            fixed0 = sg + d + std::string(static_cast<size_t>(decpt - n), '0') + ".";
        }
        cand.push_back(fixed0);
        const std::string mant = d.substr(0, 1) + (n > 1 ? "." + d.substr(1) : std::string("."));
        cand.push_back(sg + mant + "e" + std::to_string(decpt - 1));
        if (!fixedNo0.empty()) cand.push_back(fixedNo0);
        if (n > 1) cand.push_back(sg + "." + d + "e" + std::to_string(decpt));
    }
    std::string best;
    for (const auto& c : cand) {
        if (static_cast<int>(c.size()) > w || std::strtod(c.c_str(), nullptr) != v) continue;
        best = c;
        break;
    }
    if (best.empty()) return false;
    out = std::string(static_cast<size_t>(w) - best.size(), ' ') + best;
    return true;
}

std::string pyJsonQuote(const std::string& in) {
    std::string s = "\"";
    for (unsigned char c : in) {
        switch (c) {
            case '"': s += "\\\""; break;
            case '\\': s += "\\\\"; break;
            case '\n': s += "\\n"; break;
            case '\r': s += "\\r"; break;
            case '\t': s += "\\t"; break;
            case '\b': s += "\\b"; break;
            case '\f': s += "\\f"; break;
            default:
                if (c < 0x20) {
                    char b[8];
                    std::snprintf(b, sizeof b, "\\u%04x", c);
                    s += b;
                } else {
                    s += static_cast<char>(c);
                }
        }
    }
    return s + "\"";
}

std::string canonicalJson(const json::Value& v) {
    switch (v.type) {
        case VT::Null: return "null";
        case VT::Bool: return v.b ? "true" : "false";
        case VT::Int: return std::to_string(v.i);
        case VT::Real: return pyFloatRepr(v.d);
        case VT::String: return pyJsonQuote(v.s);
        case VT::Array: {
            std::string s = "[";
            for (size_t k = 0; k < v.arr.size(); ++k) s += (k ? "," : "") + canonicalJson(v.arr[k]);
            return s + "]";
        }
        case VT::Object: {
            std::vector<const std::pair<std::string, json::Value>*> kv;
            for (const auto& p : v.obj) kv.push_back(&p);
            std::sort(kv.begin(), kv.end(), [](const auto* a, const auto* b) { return a->first < b->first; });
            std::string s = "{";
            for (size_t k = 0; k < kv.size(); ++k) s += (k ? "," : "") + pyJsonQuote(kv[k]->first) + ":" + canonicalJson(kv[k]->second);
            return s + "}";
        }
    }
    return "null";
}

bool opYaml(const Variable& v, double value, std::string& out, std::string& why) {
    if (v.op.type != VT::Object) { why = "op 가 객체가 아니다(내부)"; return false; }
    auto scalar = [&](const json::Value& x, std::string& s) {
        switch (x.type) {
            case VT::String: s = pyJsonQuote(x.s); return true;   // YAML 큰따옴표 — 이스케이프는 JSON 과 같은 꼴(yamlDecodeQuotedScalar 가 푼다)
            case VT::Int: s = std::to_string(x.i); return true;
            case VT::Real: s = pyFloatRepr(x.d); return true;
            case VT::Bool: s = x.b ? "true" : "false"; return true;
            default: return false;
        }
    };
    std::string body = "  - type: ";
    std::string t;
    scalar(*v.op.get("type"), t);
    body += t + "\n";
    bool fieldDone = false;
    for (const auto& [k, x] : v.op.obj) {
        if (k == "type") continue;
        bool okName = !k.empty();
        for (char ch : k) okName = okName && (std::isalnum(static_cast<unsigned char>(ch)) || ch == '_');
        if (!okName) { why = "op 칸 이름 '" + k + "' — [A-Za-z0-9_] 만 받는다"; return false; }
        std::string s;
        if (k == v.opField) { s = v.integer ? std::to_string(static_cast<long long>(value)) : pyFloatRepr(value); fieldDone = true; }
        else if (x.type == VT::Array) {
            s = "[";
            for (size_t i = 0; i < x.arr.size(); ++i) {
                std::string e;
                if (!scalar(x.arr[i], e)) { why = "op 칸 '" + k + "' — 목록 안에 글 · 수 · 불이 아닌 값이 있다(이 op 칸은 받지 않는다)"; return false; }
                s += (i ? ", " : "") + e;
            }
            s += "]";
        } else if (!scalar(x, s)) {
            why = "op 칸 '" + k + "' — 글 · 수 · 불 · 그 목록이 아니다(객체 · null 은 받지 않는다)";
            return false;
        }
        body += "    " + k + ": " + s + "\n";
    }
    if (!fieldDone) body += "    " + v.opField + ": " + (v.integer ? std::to_string(static_cast<long long>(value)) : pyFloatRepr(value)) + "\n";
    out = "base_model: deck_variants_base.k\noutput: deck_variants_out\n";
    if (v.hasMaterial) out += "material:\n  E: " + pyFloatRepr(v.matE) + "\n  nu: " + pyFloatRepr(v.matNu) + "\n";
    out += "operations:\n" + body;
    return true;
}

bool parseBasisHead(const std::string& text, BasisHead& out, std::vector<Problem>& problems) {
    out = BasisHead{};
    const size_t before = problems.size();
    Reader r(problems, "basis_schema");
    Value v;
    std::string jerr;
    if (!json::parse(text, v, jerr)) { problems.push_back({"basis_json", "JSON 이 아니다 — " + jerr}); return false; }
    // 계약 §8 칸 + 이진을 읽는 데 드는 칸(nodes · layout · files) — 이월 변위장 꼴 그대로(§8 「파일」). key · bounds · nonlinearity_parts · points · op 는
    // StepForge 표본의 칸이라 받기만 한다(속을 읽지 않는다)
    if (!r.keys(v, "basis", {"format", "version", "base_deck_sha256", "deck", "variable", "unit", "baseline", "delta", "field", "valid",
                             "nonlinearity", "pids", "nodes", "layout", "files"},
                {"key", "bounds", "nonlinearity_parts", "points", "op"}))
        return false;
    if (r.str(v.get("format"), "basis.format", out.format) && out.format != "hwax-morph-basis")
        r.bad("basis.format", "'" + out.format + "' — hwax-morph-basis 만 받는다");
    if (r.integer(v.get("version"), "basis.version", 0, out.version) && out.version != 1)
        r.bad("basis.version", std::to_string(out.version) + " — 판 1 만 받는다");
    if (r.str(v.get("base_deck_sha256"), "basis.base_deck_sha256", out.baseDeckSha256) && !isHex64(out.baseDeckSha256))
        r.bad("basis.base_deck_sha256", "소문자 16진 64 자가 아니다");
    if (const Value* k = v.get("key")) r.str(k, "basis.key", out.key);
    // deck — 이월 계획 판 2 의 deck 묶음 그대로(꼴의 정본은 StepForge) — 우리는 sha256 · includes 만 읽고 나머지 칸은 지나보낸다
    if (const Value* d = v.get("deck")) {
        if (d->type != VT::Object) r.bad("basis.deck", "객체가 아니다");
        else {
            if (!d->get("sha256")) r.bad("basis.deck", "칸 'sha256' 이 없다");
            else if (r.str(d->get("sha256"), "basis.deck.sha256", out.deckSha256) && out.deckSha256 != out.baseDeckSha256)
                r.bad("basis.deck.sha256", "base_deck_sha256 과 다르다");
            const Value* inc = d->get("includes");
            if (!inc) r.bad("basis.deck", "칸 'includes' 가 없다(인클루드가 없으면 빈 목록)");
            else if (inc->type != VT::Array) r.bad("basis.deck.includes", "배열이 아니다");
            else
                for (size_t k = 0; k < inc->arr.size(); ++k) {
                    const std::string w = "basis.deck.includes[" + std::to_string(k) + "]";
                    if (!r.keys(inc->arr[k], w, {"relpath", "sha256"}, {})) continue;
                    carryover::IncludeEntry e;
                    r.str(inc->arr[k].get("relpath"), w + ".relpath", e.relpath);
                    if (r.str(inc->arr[k].get("sha256"), w + ".sha256", e.sha256) && !isHex64(e.sha256)) r.bad(w + ".sha256", "소문자 16진 64 자가 아니다");
                    out.deckIncludes.push_back(e);
                }
        }
    }
    if (r.str(v.get("variable"), "basis.variable", out.variable) && !nameOk(out.variable))
        r.bad("basis.variable", "'" + out.variable + "' 이 [a-z0-9_]{1,40} 꼴이 아니다");
    r.str(v.get("unit"), "basis.unit", out.unit);
    r.number(v.get("baseline"), "basis.baseline", out.baseline);
    if (r.number(v.get("delta"), "basis.delta", out.delta) && !(out.delta != 0)) r.bad("basis.delta", "0 이다");
    if (r.str(v.get("field"), "basis.field", out.field) && !plainName(out.field))
        r.bad("basis.field", "'" + out.field + "' — 머리 폴더 바로 아래의 맨 이름만 받는다");
    if (r.pair(v.get("valid"), "basis.valid", out.validLo, out.validHi)) {
        if (!(out.validLo < out.validHi)) r.bad("basis.valid", "아래 < 위 가 아니다");
        else if (out.baseline < out.validLo || out.baseline > out.validHi) r.bad("basis.valid", "기준값(baseline)을 품지 않는다(계약 §8)");
    }
    if (const Value* nl = v.get("nonlinearity")) {
        if (!nl->isNull() && r.number(nl, "basis.nonlinearity", out.nonlinearity) && out.nonlinearity < 0)
            r.bad("basis.nonlinearity", "음수다");
    }
    if (const Value* p = v.get("pids")) {
        if (p->type != VT::Array || p->arr.empty()) r.bad("basis.pids", "PID 하나 이상의 배열이 아니다");
        else {
            std::set<long long> seen;
            for (size_t k = 0; k < p->arr.size(); ++k) {
                long long pid = 0;
                if (r.integer(&p->arr[k], "basis.pids[" + std::to_string(k) + "]", 1, pid)) {
                    if (!seen.insert(pid).second) r.bad("basis.pids", "PID " + std::to_string(pid) + " 가 두 번");
                    out.pids.push_back(pid);
                }
            }
        }
    }
    // files — field 줄의 지문 · 바이트(이월 계획의 files 와 같은 꼴 — 동반 파일은 지문으로 대조한다)
    if (const Value* f = v.get("files")) {
        if (f->type != VT::Array) r.bad("basis.files", "배열이 아니다");
        else {
            bool found = false;
            for (size_t k = 0; k < f->arr.size(); ++k) {
                const std::string w = "basis.files[" + std::to_string(k) + "]";
                if (!r.keys(f->arr[k], w, {"name", "sha256", "bytes"}, {})) continue;
                std::string name, sha;
                long long bytes = 0;
                r.str(f->arr[k].get("name"), w + ".name", name);
                if (r.str(f->arr[k].get("sha256"), w + ".sha256", sha) && !isHex64(sha)) r.bad(w + ".sha256", "소문자 16진 64 자가 아니다");
                r.integer(f->arr[k].get("bytes"), w + ".bytes", 0, bytes);
                if (name == out.field && !out.field.empty()) {
                    if (found) r.bad(w + ".name", "'" + name + "' 가 두 번");
                    found = true;
                    out.fieldSha256 = sha;
                    out.fieldBytes = bytes;
                }
            }
            if (!found && !out.field.empty()) r.bad("basis.files", "field 파일 '" + out.field + "' 의 줄이 없다");
        }
    }
    // 이진 차례 — 이월 변위장 리더(layout · readField)를 그대로 쓴다
    long long nodes = 0;
    if (r.integer(v.get("nodes"), "basis.nodes", 1, nodes)) {
        out.head.present = true;
        out.head.built = true;
        out.head.file = out.field;
        out.head.nodes = nodes;
        out.head.bytes = out.fieldBytes;
        if (const Value* L = v.get("layout")) {
            std::vector<carryover::Problem> lp;
            carryover::readFieldLayout(*L, "basis.layout", out.head, lp);
            for (const auto& p : lp) problems.push_back({"basis_layout", p.detail});
        }
    }
    return problems.size() == before;
}

std::string keyJson(const json::Value& v) {
    switch (v.type) {
        case VT::Real:
            // 값이 정수인 실수는 정수 글로(2.0 → 2 · −0.0 → 0) — 적은 수 글자가 달라도 같은 정의는 같은 열쇠(사용자 결정 12-19 D13)
            if (std::isfinite(v.d) && v.d == std::floor(v.d) && std::fabs(v.d) < 9007199254740992.0) {
                char b[32];
                std::snprintf(b, sizeof b, "%.0f", v.d + 0.0);
                return b;
            }
            return pyFloatRepr(v.d);
        case VT::Array: {
            std::string s = "[";
            for (size_t k = 0; k < v.arr.size(); ++k) s += (k ? "," : "") + keyJson(v.arr[k]);
            return s + "]";
        }
        case VT::Object: {
            std::vector<const std::pair<std::string, json::Value>*> kv;
            for (const auto& p : v.obj) kv.push_back(&p);
            std::sort(kv.begin(), kv.end(), [](const auto* a, const auto* b) { return a->first < b->first; });
            std::string s = "{";
            for (size_t k = 0; k < kv.size(); ++k) s += (k ? "," : "") + pyJsonQuote(kv[k]->first) + ":" + keyJson(kv[k]->second);
            return s + "}";
        }
        default:
            return canonicalJson(v);
    }
}

std::string batchKey(const std::string& deckSha256, const std::vector<carryover::IncludeEntry>& includes,
                     const std::vector<Variable>& vars, const std::vector<BasisDigest>& bases,
                     const std::vector<std::array<std::string, 3>>& files) {
    auto str = [](const std::string& s) { json::Value v; v.type = VT::String; v.s = s; return v; };
    json::Value root;
    root.type = VT::Object;
    json::Value b;
    b.type = VT::Array;
    std::vector<BasisDigest> bs = bases;
    std::sort(bs.begin(), bs.end(), [](const BasisDigest& x, const BasisDigest& y) { return x.variable < y.variable; });
    for (const auto& d : bs) {
        json::Value row;
        row.type = VT::Array;
        row.arr = {str(d.variable), str(d.headSha256), str(d.fieldSha256)};
        b.arr.push_back(row);
    }
    json::Value inc;
    inc.type = VT::Array;
    for (const auto& e : includes) {
        json::Value row;
        row.type = VT::Array;
        row.arr = {str(e.relpath), str(e.sha256)};
        inc.arr.push_back(row);
    }
    // 변수 정의는 적힌 차례 그대로 — 옮김(move · rotate · gap) · op 는 정의 차례로 겹쳐 걸어 차례가 덱을 바꾼다(사용자 결정 12-19 D2 · 값 지문은 이름 차례 그대로)
    json::Value vs;
    vs.type = VT::Array;
    for (const auto& v : vars) vs.arr.push_back(v.raw);
    json::Value fmt;
    fmt.type = VT::Int;
    fmt.i = kOutputFormat;
    root.obj = {{"bases", b}, {"deck", str(deckSha256)}, {"includes", inc}, {"output_format", fmt}, {"variables", vs}};
    if (!files.empty()) {   // 덱을 바꾸는 바깥 파일(내용 지문) — 같은 정의라도 dat_file · 재질 DB 가 바뀌면 다른 폴더(적대적 검토 12-19 #3)
        std::vector<std::array<std::string, 3>> fs = files;
        std::sort(fs.begin(), fs.end());
        json::Value fl;
        fl.type = VT::Array;
        for (const auto& f : fs) {
            json::Value row;
            row.type = VT::Array;
            row.arr = {str(f[0]), str(f[1]), str(f[2])};
            fl.arr.push_back(row);
        }
        root.obj.push_back({"files", fl});
    }
    return util::sha256Hex(keyJson(root)).substr(0, 12);
}

bool buildEdits(const std::vector<Variable>& vars, const DeckFacts& facts, const std::map<std::string, const Basis*>& bases,
                const std::map<std::string, NormValue>& values, Edits& out, std::string& why) {
    out = Edits{};
    auto pidsOf = [&](const std::string& n) {
        auto it = facts.pids.find(n);
        return it == facts.pids.end() ? std::vector<int>() : it->second;
    };
    for (const auto& v : vars) {
        auto vi = values.find(v.name);
        if (vi == values.end()) { why = "변수 " + v.name + " 의 값이 없다(내부)"; return false; }
        const double x = vi->second.num();
        if (v.kind == VarKind::MorphBasis) {
            auto bi = bases.find(v.name);
            if (bi == bases.end() || !bi->second) { why = "변수 " + v.name + " 의 기저가 없다(내부)"; return false; }
            const Basis& b = *bi->second;
            if (x < b.head.validLo || x > b.head.validHi) {
                why = v.name + "=" + pyFloatRepr(x) + " 가 기저의 유효 범위 valid [" + pyFloatRepr(b.head.validLo) + ", " + pyFloatRepr(b.head.validHi) +
                      "] 밖이다 — 선형 합이 형상을 말하지 않는다(계약 §8 — 그 값은 cad_op 설계안으로)";
                return false;
            }
            out.morphVars.push_back(v.name);
            const double sc = (x - b.head.baseline) / b.head.delta;
            if (sc == 0) continue;
            for (size_t i = 0; i < b.field.node.size(); ++i) {
                auto& d = out.morph[static_cast<int>(b.field.node[i])];
                for (int k = 0; k < 3; ++k) d[static_cast<size_t>(k)] += sc * b.field.disp[3 * i + static_cast<size_t>(k)];
            }
            continue;
        }
        switch (v.param) {
            case Param::ShellT: {
                Edits::ShellT s;
                s.var = v.name;
                s.pids = pidsOf(v.name);
                auto si = facts.secid.find(v.name);
                s.secid = si == facts.secid.end() ? 0 : si->second;
                s.t = x;
                out.shellT.push_back(s);
                break;
            }
            case Param::Move:
            case Param::Rotate:
            case Param::Gap: {
                Geo g;
                g.kind = v.param == Param::Move ? Geo::Kind::Move : v.param == Param::Rotate ? Geo::Kind::Rotate : Geo::Kind::Gap;
                g.var = v.name;
                g.pids = pidsOf(v.name);
                if (v.param == Param::Gap) {
                    auto oi = facts.other.find(v.name);
                    if (oi != facts.other.end()) g.other = oi->second;
                }
                g.dir = v.param == Param::Rotate ? v.axis : v.direction;
                g.pivot = v.pivot;
                g.amount = x;
                out.geo.push_back(g);
                break;
            }
            case Param::Friction: {
                auto ci = facts.contactIndex.find(v.name);
                out.friction.push_back({v.name, ci == facts.contactIndex.end() ? -1 : ci->second, x});
                break;
            }
            case Param::AddMass: {
                const auto p = pidsOf(v.name);
                out.mass.push_back({v.name, p.empty() ? 0 : p[0], x});
                break;
            }
            case Param::Mat: {
                const std::string choice = vi->second.v.type == json::Value::Type::String ? vi->second.v.s : std::string();
                int key = 0;
                auto fi = facts.matKey.find(v.name);
                if (fi != facts.matKey.end()) {
                    auto ki = fi->second.find(choice);
                    if (ki != fi->second.end()) key = ki->second;
                }
                if (key <= 0) { why = "변수 " + v.name + " — 재질 「" + choice + "」 의 DB 열쇠가 없다(내부)"; return false; }
                out.mat.push_back({v.name, pidsOf(v.name), key, choice});
                break;
            }
            case Param::Op: {
                Edits::Op o;
                o.var = v.name;
                o.field = v.opField;
                o.value = x;
                o.configDir = facts.configDir;
                if (!opYaml(v, x, o.yaml, why)) { why = "변수 " + v.name + " — " + why; return false; }
                out.op.push_back(o);
                break;
            }
            case Param::None:
                why = "변수 " + v.name + " — param 이 없다(내부)";
                return false;
        }
    }
    return true;
}

}  // namespace variants
}  // namespace KooRemapper
