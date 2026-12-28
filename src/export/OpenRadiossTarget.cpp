// OpenRadioss 대상 — starter 가 LS-DYNA 덱을 직접 읽는다. 읽히는 카드는 그대로 두고, 거절당하거나 말없이 버려지는 카드는 빼고(주석 한 줄), 다르게 읽히는 카드는 같은 뜻으로 고쳐 적은 .k 를 쓴다
//
// 근거는 rules/openradioss.inc(키워드) · rules/openradioss_fields.inc(칸)에 있다 — starter 0809b7b(2025-11-07) 를 말뭉치와 작은 덱으로 잰 것이다.
// 여기서 하는 고쳐 쓰기는 스물셋이다. ⑤ · ⑥ · ⑯ ~ ⑲ · ㉒ 는 OpenRadiossRefs.cpp 에 있다. 카드의 &변수는 그 앞에서 값으로 바뀌어 있다(DeckParameters.cpp — 덱을 읽을 때).
//   ① 절점 · 요소 줄이 표준 칸에 안 맞으면 다시 적는다 — starter 는 어긋난 셸을 오류 없이 버리고(rc 0) 어긋난 좌표를 0 으로 읽는다.
//      첫 절점과 겹친 삼각 셸(n1 n2 n3 n1)은 겹친 절점을 셋째 · 넷째로 돌린다(starter 오류 22). 10 절점 사면체의 N8 ~ N10 은 starter 가 읽는 차례로
//      바꾼다 — 그대로면 중간절점이 다른 변에 붙어 rc 0 으로 질량이 30 % 줄었다(단위 사면체 · 재 봄)
//   ② 쉼표 사이가 빈 칸을 0 으로 채우고(starter 는 `1,,2` 를 오류 100104 로 거절한다 — LS-DYNA 에서 빈 칸 = 0 = 기본값), 블록 끝의 빈 줄을 뗀다
//      (starter 는 빈 줄을 0 인 카드로 읽어 절점 · 곡선이 오류 56 · 156 이 된다)
//   ③ 거절당하는 접촉 이름을 받는 이름으로 바꾼다(kRename)
//   ④ 시간 곡선이 해석 끝보다 먼저 끝나면 0 인 점을 이은 새 곡선을 하중에 물린다 — LS-DYNA 는 곡선이 끝나면 0, OpenRadioss 는 마지막 두 점의 직선을 잇는다.
//      덱의 곡선은 고치지 않는다(재질이 같은 곡선을 쓸 수 있다 — 항복이 0 으로 떨어진다).
//      강제 운동의 BIRTH 는 곡선을 그만큼 뒤로 민 새 곡선으로 옮긴다 — LS-DYNA 는 가로축을 밀고 OpenRadioss 는 밀지 않는다.
//      동적 이완에서만 쓰는 곡선(SIDR 1)의 하중 · 운동은 뺀다 — starter 는 SIDR 을 보지 않고 본 해석에 건다
//   ⑤ 강체 절점에 건 구속은 그 강체의 절점 전체에, 강제 운동은 _RIGID 로 건다 — 강체 절점의 일부만 담은 세트의 구속은 말없이 사라지고(전부면 맞다),
//      절점 세트로 건 운동은 강체를 움직이지 못한다. 연성 절점이 섞인 세트는 변환기가 강체 몫으로 갈아치우므로 가른다
//   ⑥ 절점 카드의 구속 칸(TC · RC)을 *BOUNDARY_SPC_SET 으로 옮긴다 — starter 는 그 칸을 읽지 않는다. 강체 절점의 몫은 ⑤ 와 같다
//   ⑦ *LOAD_SHELL_SET · *LOAD_SHELL_ELEMENT 를 세그먼트 세트의 압력으로 옮긴다 — starter 가 「면이 없다」(오류 3066)로 멈춘다
//   ⑧ *PART — 상태식을 쓰지 않는 파트의 EOSID 를 0 으로(오류 824 · 3046), 요소가 없고 재질이나 섹션도 없는 파트는 뺀다(오류 178 · 179)
//   ⑨ *PART_COMPOSITE — 층 카드의 빈 칸을 0 으로 채운다(빈 TMID 칸 뒤의 층이 rc 0 으로 사라진다). 탄성 재질의 층은 항복이 1e20 인 탄소성 사본을
//      가리키게 한다 — 적층 섹션(/PROP/TYPE51)은 LAW1 을 받지 않는다(오류 658). 한 재질 셸로 견주면 같은 답이다(재 봄)
//   ⑩ *MAT_GENERAL_VISCOELASTIC → *MAT_HYPERELASTIC_RUBBER(N 0) — 그대로면 LAW42 가 되어 전단이 17 ~ 30 % 뻣뻣하고 부피 강성이 두 배다. 바꾼 꼴은
//      한 요소로 손식과 0.12 % 안에서 맞는다(재질 조사 one/v77h · v77h2 · v77hv)
//   ⑪ 터무니없이 단단한 재질(대개 단위가 다른 바닥)이 있으면 벌점 접촉의 SOFT 를 1 로 — 그대로면 닿자마자 발산한다(softStiffness)
//   ⑫ 받지 않는 재질은 같은 번호의 탄성 재질로, 받지 않는 솔리드 섹션(PERI · EFG · SPG)은 여느 솔리드(ELFORM 1)로 — 그대로 빼면 파트가 비어 멈춘다
//      (오류 178 · 179). 값은 ExportMaterials.h 가 읽는다(사용자 결정 2026-12-22)
//   ⑬ 흐르는 파트(ALE · 오일러)는 파트 · 요소와 그 파트만 가리키는 접촉까지 뺀다(같은 결정 — 재질 없이 메시만 남기면 starter 가 멈춘다)
//   ⑭ 암시 · 열 덱이면 *CONTROL_TERMINATION · *CONTROL_TIMESTEP 을 뺀다 — 그대로면 준정적 덱이 명시 해석으로 돈다.
//      끝 시각이 없으면 starter 의 engine 파일에 /RUN 이 없어 engine 이 멈춘다(재 봄)
//   ⑮ 깨지는 접착(접촉의 TIEBREAK · *CONSTRAINED_TIED_NODES_FAILURE)은 깨지지 않는 묶음으로 적는다(사용자 결정 2026-12-22) — 그대로면 접촉은 묶임이
//      말없이 사라지고, 뒤엣것은 모르는 이름이라 멈춘다
//   ⑯ 그 카드만 20 칸인 키워드(이름 끝의 `+`)는 덱의 폭으로 다시 적는다 — 그대로면 요소가 말없이 0 개가 되거나 카드를 거절한다
//   ⑰ 세트 — starter 가 읽지 못하거나 틀리게 읽는 꼴은 푼 목록으로 적고, 쉼표로 적은 세트는 고정폭으로 다시 적는다. 풀지 못한 세트는 빼고, 덱에 없거나
//      뺀 것(세트 · 파트 · 강체 · 곡선 · 좌표계 · 절점 …)을 가리키는 카드까지 내린다 — starter 는 없는 것을 말없이 모델 전체로 보는 자리가 있다(초기 속도 · 벽)
//   ⑱ LONG · 쉼표로 적은 강제 운동 카드의 빈 SF · DEATH · BIRTH 를 0.0 으로 채운다 — 그대로면 오류 137 로 멈춘다
//   ⑲ *INITIAL_VELOCITY_NODE 의 국소 좌표계는 전역 성분으로, 벽 · 초기 속도의 상자(BOXID)는 절점 세트로 적는다 — 둘 다 읽히지 않는다
//   ⑳ *MAT_RIGID 의 CMO ±2 는 ±1 로 — 그대로면 구속이 통째로 사라진다. 접촉의 상대 쪽 두께(SBST)만 있으면 SFSAT 1.0 을 적는다 — 그래야 읽힌다
//   ㉑ 늘 켜진 *BOUNDARY_SPC_…_BIRTH_DEATH 는 보통 구속으로 적는다(켜고 끄는 시각은 읽히지 않는다)
//   ㉒ 곡선의 배율 · 옮김(SFA · SFO · OFFA · OFFO)은 점에 셈해 넣는다(plainCurves) — 곡선을 다시 짓는 재질에서 starter 가 그것을 잊는다
//   ㉓ 시험 곡선으로 준 고무 — 027 은 시편 치수로 나눈 새 곡선을 물리고, PR 이 음수인 077 의 둘째 줄을 뺀다(rubber)
//   ㉔ 초기 속도 — 절점마다 적은 것은 세트 카드의 NSIDEX 로 지키고, 뒤 세트에 준 0 은 1.0E-20 으로 적는다(nodeSpeeds · zeroSpeeds)
#include "export/OpenRadiossWriter.h"

#include "commands/contact_helpers.h"   // ct_parseContacts — 접촉 카드 자리의 정본
#include "commands/kw_util.h"           // kw_setField — 칸 하나를 제자리에서
#include "parser/MaterialIds.h"          // matids::inUse — 한 키워드 아래 쌓인 재질까지
#include "parser/NewNodeRefs.h"          // realField — 실수 하나를 칸에
#include "util/MidNodeOrder.h"           // midorder::tet10Edges
#include "util/StrictJson.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <map>
#include <set>
#include <unordered_map>
#include <unordered_set>

namespace KooRemapper {
namespace solver_export {
namespace rad {
namespace {

const Rule kRules[] = {
#include "rules/openradioss.inc"
};

struct LostField {
    const char* key;
    int row, col;
    const char* name;
    double ok;      // 0 말고도 그대로 둬도 되는 값(기본값)
    int period;     // 한 블록에 여러 벌이면 한 벌의 줄 수, 아니면 0
    const char* forms = nullptr;      // 이 요소 식(ELFORM — 빈칸으로 나눈 번호)에서만 뜻이 있는 칸이면 그 목록
};
const LostField kLost[] = {
#include "rules/openradioss_fields.inc"
};

// 거절당하는 접촉 이름 → 받는 이름(긴 것부터 본다). 꼬리(_ID · _MPP)는 남긴다
const std::pair<const char*, const char*> kRename[] = {
    {"*CONTACT_FORMING_ONE_WAY_SURFACE_TO_SURFACE", "*CONTACT_AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE"},
    {"*CONTACT_FORMING_SURFACE_TO_SURFACE", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"},
    {"*CONTACT_ONE_WAY_SURFACE_TO_SURFACE", "*CONTACT_AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE"},
    {"*CONTACT_SURFACE_TO_SURFACE", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"},
    {"*CONTACT_SINGLE_SURFACE", "*CONTACT_AUTOMATIC_SINGLE_SURFACE"},
    {"*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE", "*CONTACT_TIED_SURFACE_TO_SURFACE"},      // FS · FD 가 깨지는 응력이다 — tieCard 가 말한다
    {"*CONTACT_TIED_SHELL_EDGE_TO_SOLID", "*CONTACT_TIED_SHELL_EDGE_TO_SURFACE"},          // starter 의 TYPE2 는 솔리드 면에 묶은 셸 모서리의 굽힘도 전한다(재 봄 — 물린 띠처럼 휜다)
};

// 풀이의 뜻은 없지만(ignored) 남겨 두는 출력 요청 — starter 가 /TFILE · /ANIM · /TH 로 받는 것(convertcards.cxx:79-140 · 412-1029)
const char* const kKeep[] = {
    "*DATABASE_ABSTAT", "*DATABASE_BNDOUT", "*DATABASE_ELOUT", "*DATABASE_GLSTAT", "*DATABASE_JNTFORC", "*DATABASE_MATSUM", "*DATABASE_NCFORC",
    "*DATABASE_NODFOR", "*DATABASE_NODOUT", "*DATABASE_RBDOUT", "*DATABASE_RCFORC", "*DATABASE_RWFORC", "*DATABASE_SECFORC", "*DATABASE_SPCFORC",
    "*DATABASE_SWFORC", "*DATABASE_TPRINT", "*DATABASE_BINARY_D3PLOT", "*DATABASE_BINARY_D3DUMP", "*DATABASE_BINARY_INTFOR", "*DATABASE_EXTENT_BINARY",
    "*DATABASE_HISTORY_NODE", "*DATABASE_HISTORY_NODE_ID", "*DATABASE_HISTORY_NODE_SET", "*DATABASE_HISTORY_SOLID", "*DATABASE_HISTORY_SOLID_ID", "*DATABASE_HISTORY_SHELL",
    "*DATABASE_HISTORY_SHELL_ID", "*DATABASE_HISTORY_BEAM", "*DATABASE_HISTORY_BEAM_ID", "*DATABASE_CROSS_SECTION_SET", "*DATABASE_CROSS_SECTION_SET_ID",
    "*DATABASE_CROSS_SECTION_PLANE", "*DATABASE_CROSS_SECTION_PLANE_ID", "*DATABASE_NODAL_FORCE_GROUP", "*TITLE",
};

}  // namespace

// 한 블록에 여러 벌이면 벌마다 첫 줄의 차례(rows 안) — 섹션은 가운데 모델이 읽은 자리, 절점 강체는 nodalBodies, 벽은 walls, 그 밖은 줄 수(0 이면 한 벌)
std::vector<size_t> OrWriter::headsOf(size_t b, const std::vector<size_t>& rows, size_t period) const {
    std::vector<size_t> v;
    if (starts(B(b).keyword, "*SECTION_")) {
        for (size_t i = 0; i < rows.size(); ++i)
            if (std::any_of(m_.sections.begin(), m_.sections.end(), [&](const auto& s) { return s.second.block == static_cast<int>(b) && s.second.card1 == rows[i]; })) v.push_back(i);
    } else if (const bool wall = starts(B(b).keyword, "*RIGIDWALL_"); wall || starts(B(b).keyword, "*CONSTRAINED_NODAL_RIGID_BODY"))
        for (const Card& c : wall ? walls(b) : nodalBodies(b)) v.push_back(static_cast<size_t>(std::find(rows.begin(), rows.end(), c.line) - rows.begin()));
    if (v.empty()) for (size_t i = 0; i < rows.size(); i += period ? period : rows.size()) v.push_back(i);
    return v;
}

// 블록 하나의 접촉 카드 자리(now — 여기까지 고쳐 적은 글에서). 덱의 폭을 넘겨야 LONG=Y 덱의 SSTYP · SSID 를 제 칸에서 읽는다
std::vector<ContactDef> OrWriter::contactOf(size_t b, bool now) const {
    if (now && out_[b].changed) return ct_parseContacts(out_[b].text, m_.deck.fieldWidth);
    return ct_parseContacts(std::vector<std::string>(L().begin() + static_cast<std::ptrdiff_t>(B(b).begin), L().begin() + static_cast<std::ptrdiff_t>(B(b).end)), m_.deck.fieldWidth);
}

// ── 읽지 않는 칸 ────────────────────────────────────────────────────────────

void OrWriter::lostFields(size_t b, Ledger& led) {
    std::string kw = bare(starts(B(b).keyword, "*CONTACT_") ? nameNow(b) : B(b).keyword);   // 접촉은 고쳐 적은 이름으로 본다(renameContact)
    std::map<int, size_t> contactRow;
    std::vector<size_t> rows;
    if (starts(kw, "*CONTACT_")) {
        const auto c = contactOf(b, false);
        if (c.empty()) return;
        for (int k = 0; k < 3; ++k) if (c[0].cardLine[k] >= 0) contactRow[k] = B(b).begin + static_cast<size_t>(c[0].cardLine[k]);
        if (c[0].layoutKnown)
            for (size_t k = 0; k < c[0].optLines.size(); ++k) contactRow[10 + static_cast<int>(k)] = B(b).begin + static_cast<size_t>(c[0].optLines[k]);
    } else rows = cardsOf(b);
    if (const auto parts = partCards(b); !parts.empty()) {      // 옵션이 붙은 꼴도 번호 줄은 같다
        kw = "*PART";
        rows.clear();
        for (const Card& c : parts) rows.insert(rows.end(), {c.all[0], c.line});
    }
    std::string list;
    std::set<std::string> said;
    for (const LostField& f : kLost) {
        const size_t n = std::strlen(f.key);
        if (f.key[n - 1] == '*' ? kw.compare(0, n - 1, f.key, n - 1) != 0 : kw != f.key) continue;
        auto look = [&](size_t line) {
            double v = 0;
            const auto c = cut(b, line);
            if (!numOf(c, static_cast<size_t>(f.col), v) || v == 0 || (f.ok != 0 && v == f.ok) || (f.ok >= 1e20 && v >= f.ok)) return;
            if (said.insert(f.name).second) list += (list.empty() ? "" : " · ") + std::string(f.name) + " " + deckscan::trim(c[static_cast<size_t>(f.col)]);
        };
        if (starts(kw, "*CONTACT_")) {
            const auto it = contactRow.find(f.row);
            if (it != contactRow.end()) look(it->second);
        } else
            for (const size_t r : headsOf(b, rows, static_cast<size_t>(f.period))) {
                const size_t at = r + static_cast<size_t>(f.row);
                if (at >= rows.size()) continue;
                if (f.forms && ((" " + std::string(f.forms) + " ").find(" " + std::to_string(intOf(cut(b, rows[r]), 1)) + " ") == std::string::npos ||
                                (f.row && starts(deckscan::trim(L()[rows[at]]), "SECTION")))) continue;      // STYPE 으로 적은 보 단면은 칸의 뜻이 다르다(Vol_I 222940)
                look(rows[at]);
            }
    }
    if (!list.empty()) led.mark(static_cast<int>(b), Cls::Approx, "starter 가 읽지 않는 칸이 있다 — " + list);
}

// 점용접 보(ELFORM 9)의 단면 — starter 는 원(CST 1)일 때만 속성을 만들고, 두 끝(TS1 · TS2 와 TT1 · TT2)의 평균을 쓴다 — 빈 칸이면 0 으로 쳐 지름이 반이 된다(convertprops.cxx:1433-1454 · 2129-2150)
void OrWriter::weldSection(size_t b, size_t card1, size_t card2, Ledger& led) {
    const auto f = cut(b, card1), t = cut(b, card2);
    const int w = width(b);
    const bool round = realOf(f, 4) == 1;
    const double s1 = realOf(t, 0), t1 = realOf(t, 2);
    double s = (s1 + (realOf(t, 1) != 0 ? realOf(t, 1) : s1)) / 2, q = (t1 + (realOf(t, 3) != 0 ? realOf(t, 3) : t1)) / 2;
    if (!round) {
        s = 2 * std::sqrt(s * (q > 0 ? q : s) / M_PI);
        q = 0;
        setCell(b, card1, 4, "1.0");
        led.mark(static_cast<int>(b), Cls::Approx, "네모 단면의 점용접 보를 넓이가 같은 원(지름 " + real(std::round(s * 1e6) / 1e6) + ")으로 적었다 — starter 는 원이 아니면 속성을 만들지 않고 멈춘다");
        rewrites_.push_back("*SECTION_BEAM " + std::to_string(intOf(f, 0)) + " 의 네모 단면을 넓이가 같은 원으로");
    }
    size_t k = 0;
    for (const double v : {s, s, q, q}) { if (!round || realOf(t, k) != v) setCell(b, card2, k, newnoderefs::realField(v, w)); ++k; }
}

// 점용접 보의 섹션을 함께 쓰는 다른 재질의 파트 — starter 가 그 파트의 속성을 만들지 않고 멈춘다(오류 178 · 60 · 225). ELFORM 1 로 적은 사본을 걸어 준다
void OrWriter::plainBeam(size_t b, size_t card1, size_t card2, const std::vector<int>& parts, Ledger& led) {
    const auto f = cut(b, card1), t = cut(b, card2);
    const bool round = realOf(f, 4) == 1;
    const double s1 = realOf(t, 0), t1 = realOf(t, 2);
    const double s = (s1 + (realOf(t, 1) != 0 ? realOf(t, 1) : s1)) / 2, q = (t1 + (realOf(t, 3) != 0 ? realOf(t, 3) : t1)) / 2;
    auto num = [](double v) { return newnoderefs::realField(v, 10); };
    const int id = fresh(sectionIds_);
    addCards({"*SECTION_BEAM", i10(id) + i10(1) + num(realOf(f, 2)) + num(2) + num(round ? 1 : 0), num(s) + num(round || q <= 0 ? s : q)});
    std::string list;
    for (const int pid : parts) {
        const size_t at = static_cast<size_t>(m_.parts.at(pid).block);
        for (const Card& c : partCards(at)) if (idOf(cut(at, c.line), 0) == pid) setCell(at, c.line, 1, std::to_string(id));
        list += (list.empty() ? "" : " · ") + std::to_string(pid);
    }
    led.mark(static_cast<int>(b), round && q > 0 ? Cls::Dropped : Cls::Approx, "점용접 재질이 아닌 파트 " + list + " 에는 ELFORM 1 로 적은 사본(섹션 " + std::to_string(id) + ")을 걸었다 — starter 는 점용접 보의 섹션을 다른 재질과 함께 쓰면 멈춘다(오류 178 · 60)" +
             (round && q > 0 ? std::string(". 안지름(TT1)은 사본에 옮기지 못해 속이 찬 봉이 된다") : std::string()));
    rewrites_.push_back("*SECTION_BEAM " + std::to_string(intOf(f, 0)) + " 을 함께 쓰던 파트 " + list + " 의 섹션을 사본 " + std::to_string(id) + " 으로");
}

// 적분점으로 짓는 보(ELFORM 1 · 4)의 단면 — starter 는 네모의 두 변을 TS1 · TS2 에서만 읽고(convertprops.cxx:1207-1227) 둘째 변은 t 방향이다(hm_read_prop18.F:578).
// 그대로 두면 1 × 3 보가 1 × 1 이 되고, 원형 관은 안지름(TT1)이 버려져 속이 찬 봉이 된다(재 봄)
void OrWriter::beamSection(size_t b, size_t card1, size_t card2, Ledger& led) {
    const int bi = static_cast<int>(b);
    const auto f = cut(b, card1), t = cut(b, card2);
    const long long ef = intOf(f, 1);
    if (ef == 9) {
        bool weld = false;                             // 점용접 재질로 남는 파트가 쓰나
        std::vector<int> others;                       // 다른 재질의 파트
        for (const auto& [pid, p] : m_.parts)
            if (const auto sec = m_.sections.find(p.secid); sec != m_.sections.end() && sec->second.card1 == card1) {
                const Material* k = material(p.mid);
                if (k && starts(k->name, "*MAT_SPOTWELD") && !elastic(p.mid)) weld = true;
                else others.push_back(pid);            // 요소가 없는 파트도 — starter 는 그 속성도 찾다 멈춘다(오류 178)
            }
        if (weld && !others.empty()) plainBeam(b, card1, card2, others, led);
        if (weld) return weldSection(b, card1, card2, led);
        setCell(b, card1, 1, "1");
        led.mark(bi, Cls::Approx, "점용접 보(ELFORM 9)를 ELFORM 1 로 적었다 — starter 는 재질이 *MAT_SPOTWELD 가 아니면 이 보의 속성을 만들지 않고 멈춘다(오류 178 · 60)");
        rewrites_.push_back("*SECTION_BEAM " + std::to_string(intOf(f, 0)) + " 의 ELFORM 9 를 1 로");
    } else if (ef == 6) {                              // starter 는 ±2 만 가려 읽는다 — 1 · 3 · 12 ~ 14 의 덤프가 0 과 같다(재 봄 2026-12-24)
        if (const double v = realOf(f, 5); v != 0 && std::fabs(v) != 2)
            led.mark(bi, Cls::Approx, "이산 보의 SCOOR " + real(v) + " 은 읽히지 않는다(±2 만 가려 읽는다) — 0 으로 풀어, 국소 좌표계를 돌리는 절점과 길이가 있는 보의 되돌리는 토크가 달라진다");
        return;
    } else if (ef == 2 || ef == 3) return;
    else if (ef != 0 && ef != 1 && ef != 4) {          // 5 · 7 · 8 · 10 ~ 14 를 하나씩 넣어 봤다(2026-12-26)
        if (std::any_of(m_.parts.begin(), m_.parts.end(), [&](const auto& p) { const auto s = m_.sections.find(p.second.secid); return s != m_.sections.end() && s->second.card1 == card1; }))
            led.mark(bi, Cls::Dropped, "starter 가 받지 않는 보 요소 식이다(ELFORM " + std::to_string(ef) + ") — 그 파트의 속성을 만들지 않고 멈춘다(오류 178 · 42). 받는 것은 ELFORM 1 ~ 4 와, 이산 보 재질의 6 · 점용접 재질의 9 다");
        return;
    }
    led.mark(bi, Cls::Approx, "전단 보정 계수는 덱의 값(빈 칸이면 1)이 아니라 5/6 이 된다");
    const std::string id = std::to_string(intOf(f, 0));
    const int w = width(b);
    const double cst = realOf(f, 4), s1 = realOf(t, 0), t1 = realOf(t, 2);
    const double s = (s1 + (realOf(t, 1) != 0 ? realOf(t, 1) : s1)) / 2, q = (t1 + (realOf(t, 3) != 0 ? realOf(t, 3) : t1)) / 2;
    if (s != s1 || q != t1) led.mark(bi, Cls::Approx, "양 끝의 두께가 다른 보(TS1 · TS2 · TT1 · TT2)는 두 끝의 평균 두께 하나로 적었다");
    if (cst == 2 || realOf(f, 3) < 0) {                // 그대로면 단면적이 0 이 된다(재 봄)
        if (realOf(f, 3) < 0) setCell(b, card1, 3, "2.0");
        if (cst == 2) setCell(b, card1, 4, "0.0");
        led.mark(bi, Cls::Dropped, "사용자 적분 규칙(*INTEGRATION_BEAM)의 단면은 옮겨지지 않는다 — TS · TT 를 두 변으로 하는 네모(2 × 2 점)로 적었다");
    }
    if (s <= 0) return led.mark(bi, Cls::Dropped, "단면 치수(TS1)가 0 이라 starter 가 오류 2092 로 멈춘다(보마다 적은 치수는 읽히지 않는다) — 섹션에 치수를 적는다");
    if (cst != 1 && t1 == 0) return led.mark(bi, Cls::Approx, "t 방향 두께(TT1)가 비어 있어 TS1 을 한 변으로 하는 정사각형이 된다");
    if (cst != 1) {
        setCell(b, card2, 0, newnoderefs::realField(s, w));
        setCell(b, card2, 1, newnoderefs::realField(q, w));
        rewrites_.push_back("*SECTION_BEAM " + id + " 의 t 방향 두께를 starter 가 둘째 변으로 읽는 TS2 칸에");
        return;
    }
    if (s != s1) for (const size_t k : {0, 1}) setCell(b, card2, k, newnoderefs::realField(s, w));
    if (q <= 0) return;
    if (q >= s) return led.mark(bi, Cls::Dropped, "원형 관의 안지름(TT1 " + real(q) + ")이 바깥지름(TS1 " + real(s) + ")보다 작지 않아 단면적이 0 이하다 — 덱의 값을 그대로 두며 starter 는 안지름을 읽지 않아 속이 찬 봉이 된다");
    // 관 — 단면값으로 적는 보(ELFORM 2 → /PROP/TYPE3)로. 곡선으로 항복을 준 재질은 그 보에 쓸 수 없다(오류 3047 — 재 봄)
    bool plain = true;
    for (const auto& [pid, p] : m_.parts) {
        const auto sec = m_.sections.find(p.secid);
        if (sec == m_.sections.end() || sec->second.card1 != card1) continue;
        const Material* k = material(p.mid);
        plain = plain && (elastic(p.mid) || (k && (k->name == "*MAT_PLASTIC_KINEMATIC" || k->name == "*MAT_RIGID")));
    }
    if (!plain) return led.mark(bi, Cls::Dropped, "원형 관의 안지름(TT1 " + real(t1) + ")은 읽히지 않는다 — 속이 찬 봉이 되어 단면적이 " + real(std::round(s * s / (s * s - q * q) * 100) / 100) + " 배가 된다");
    const double area = M_PI / 4 * (s * s - q * q), inertia = M_PI / 64 * (s * s * s * s - q * q * q * q);
    setCell(b, card1, 1, "2");
    size_t k = 0;
    for (const double v : {area, inertia, inertia, 2 * inertia, 0.0, 0.0}) setCell(b, card2, k++, newnoderefs::realField(v, w));
    led.mark(bi, Cls::Approx, "원형 관은 단면값(A · ISS · ITT · J)으로 적은 ELFORM 2 보가 되게 했다 — 그대로면 속이 찬 봉이 된다");
    rewrites_.push_back("*SECTION_BEAM " + id + " 의 원형 관을 단면값으로 적은 ELFORM 2 로");
}

// 섹션 — 요소 식이 무엇이 되나(convertprops.cxx:329-460 · 583-786)
void OrWriter::sectionNotes(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    if (kw != "*SECTION_SOLID" && kw != "*SECTION_SHELL" && kw != "*SECTION_BEAM" && kw != "*SECTION_SPH") return;
    const auto rows = cardsOf(b);
    if (kw == "*SECTION_SPH") {
        const bool control = std::any_of(m_.deck.blocks.begin(), m_.deck.blocks.end(), [](const Block& k) { return k.keyword == "*CONTROL_HOURGLASS"; });
        for (const size_t r : rows) {
            const auto f = cut(b, r);
            if (!unread(f, 1) && realOf(f, 1) <= 0) {
                setCell(b, r, 1, "1.2");
                led.mark(static_cast<int>(b), Cls::Exact, "빈 CSLH 에 LS-DYNA 의 기본값 1.2 를 적었다 — 비워 두면 starter 가 다듬기 길이를 처음 값에 붙박아 둔다");
            }
            if (control && realOf(f, 4) > 0)
                led.mark(static_cast<int>(b), Cls::Approx, "처음 다듬기 길이(SPHINI " + real(realOf(f, 4)) + ")가 듣지 않는다 — *CONTROL_HOURGLASS 가 있는 덱에서는 starter 가 그 값을 지우고 입자의 부피에서 셈한다");
        }
        return;
    }
    if (kw == "*SECTION_BEAM") {
        for (const size_t r : headsOf(b, rows, 2)) if (r + 1 < rows.size()) beamSection(b, rows[r], rows[r + 1], led);
        return;
    }
    for (const size_t r : headsOf(b, rows, kw == "*SECTION_SHELL" ? 2 : 1)) {
        const auto f = cut(b, rows[r]);
        const long long ef = intOf(f, 1);
        const std::string e = "ELFORM " + std::to_string(ef);
        if (kw == "*SECTION_SOLID") {
            if (ef == 48) {
                lineOf(b, rows[r]) = kw_setField(L()[rows[r]], width(b), width(b), "1");
                led.mark(static_cast<int>(b), Cls::Dropped, "페리다이나믹스 정식은 옮겨지지 않는다 — ELFORM 1 로 적었다");
                rewrites_.push_back("*SECTION_SOLID " + std::to_string(intOf(f, 0)) + " 의 ELFORM 48 을 1 로");
            }
            if (ef == -1 || ef == -2) {     // 그대로 두면 감차 적분(-1 → Isolid 24 · -2 → 1)으로 떨어진다
                lineOf(b, rows[r]) = kw_setField(L()[rows[r]], width(b), width(b), "2");
                rewrites_.push_back("*SECTION_SOLID " + std::to_string(intOf(f, 0)) + " 의 ELFORM " + std::to_string(ef) + " 을 2 로");
            }
            led.mark(static_cast<int>(b), Cls::Approx,
                     ef == 0 || ef == 1 || ef == 48 ? e + " 은 Isolid 24(감차 적분 · 물리 안정화)가 된다"
                     : ef == -1 || ef == -2         ? e + " 을 2 로 적어 Isolid 18(2×2×2 적분)이 되게 했다 — 전단 잠김을 줄인 식은 아니다"
                     : ef == 2 || ef == 3           ? e + " 은 Isolid 18(2×2×2 적분)이 된다"
                     : ef == 5 || ef == 11 || ef == 12 ? e + "(ALE)은 메시를 따라 움직이는 보통 요소(Isolid 1)가 된다 — 물질이 메시를 지나 흐르지 않는다"
                                                    : e + " 은 OpenRadioss 기본 식(육면체 Isolid 1 · 사면체 Itetra 기본)이 된다");
            if (ef == 5 || ef == 11 || ef == 12) led.mark(static_cast<int>(b), Cls::Dropped, "ALE 는 옮겨지지 않는다");
            if (ef == 13 || ef == 60)
                led.mark(static_cast<int>(b), Cls::Approx, e + " 의 " + (ef == 13 ? "절점" : "면") + " 압력 평균이 없는 한 점 사면체가 된다 — 고무 · 소성처럼 부피가 거의 변하지 않는 재질에서 뻣뻣해진다");
            led.mark(static_cast<int>(b), Cls::Approx, "체적 점성 기본값이 qa 1.1 · qb 0.05 다(LS-DYNA 기본 1.5 · 0.06)");
            continue;
        }
        if (ef == 16 && onePoint_) {
            led.mark(static_cast<int>(b), Cls::Approx, "ELFORM 16 이 한 점 Ishell 24 가 된다 — 셸 초기 응력이 면 안 한 점(NPLANE 1)이라 완전 적분으로 적으면 starter 가 멈춘다(오류 26)");
        } else if (ef == 16) {      // 완전 적분 — 그대로 두면 한 점 QEPH(24)가 되고 -16 이면 완전 적분(12)이 된다(convertprops.cxx:718-723)
            lineOf(b, rows[r]) = kw_setField(L()[rows[r]], width(b), width(b), "-16");
            rewrites_.push_back("*SECTION_SHELL " + std::to_string(intOf(f, 0)) + " 의 ELFORM 16 을 -16 으로");
        }
        if (ef != 16 || !onePoint_)
            led.mark(static_cast<int>(b), Cls::Approx, ef == 16 ? std::string("ELFORM 16 을 -16 으로 적어 완전 적분 Ishell 12 가 되게 했다")
                                                              : e + " 은 Ishell " + (ef == 9 || ef == -16 || ef == 20 || ef == 21 || ef == 26 ? "12" : "24") + " 가 된다");
        const double shrf = realOf(f, 2);
        if (std::fabs(shrf - 5.0 / 6.0) > 1e-3)
            led.mark(static_cast<int>(b), Cls::Approx, "전단 보정 계수는 덱의 값(빈 칸이면 1)이 아니라 5/6 이 된다");
        if (r + 1 < rows.size()) {
            const auto t = cut(b, rows[r + 1]);
            const double t1 = realOf(t, 0);
            for (size_t k = 1; k < 4; ++k)
                if (const double v = realOf(t, k); v != 0 && v != t1) { led.mark(static_cast<int>(b), Cls::Approx, "두께는 T1 하나만 쓰인다 — T2 ~ T4 가 다르다"); break; }
        }
    }
}

// 층마다의 재질 각(ICOMP 1) — starter 는 두께 셸에서만 읽는다. LONG 카드면 한 줄에서 넷만 읽어 다섯째 층부터 딴 각이 되고(9 층이면 다섯이 어긋난다 — 오류 없음), 한 블록에 섹션이 더 있으면
// 멈춘다(오류 178). 표준 폭으로 적으면 둘 다 없다(재 봄 2026-12-26). 셸은 모든 층의 각이 0 이 된다 — *PART_COMPOSITE 의 각은 읽는다
void OrWriter::layerAngles(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    const bool shell = kw == "*SECTION_SHELL";
    if (!shell && kw != "*SECTION_TSHELL") return;
    const auto rows = cardsOf(b);
    const auto stack = std::count_if(m_.sections.begin(), m_.sections.end(), [&](const auto& s) { return s.second.block == static_cast<int>(b); });
    bool narrow = false;
    for (const auto& [id, s] : m_.sections) {
        const auto at = std::find(rows.begin(), rows.end(), s.card1);
        if (s.block != static_cast<int>(b) || at == rows.end()) continue;
        const auto f = cut(b, s.card1);
        const size_t layers = static_cast<size_t>(std::max(0LL, intOf(f, 3))), first = static_cast<size_t>(at - rows.begin()) + (shell ? 2 : 1);
        if (intOf(f, 6) != 1) continue;
        narrow = narrow || (width(b) >= 20 && layers > 4 && (!shell || stack > 1));
        std::string angles;
        for (size_t k = 0; shell && k < layers && first + k / 8 < rows.size(); ++k) if (const auto g = cut(b, rows[first + k / 8]); realOf(g, k % 8) != 0) angles += (angles.empty() ? "" : " · ") + deckscan::trim(g[k % 8]);
        const bool turned = !angles.empty() && std::any_of(m_.parts.begin(), m_.parts.end(), [&, sid = id](const auto& p) {
            const Material* k = p.second.secid == sid && !elastic(p.second.mid) ? material(p.second.mid) : nullptr;
            return k && [](const std::string& n) {     // 방향이 있는 재질
                for (const char* w : {"ORTHO", "ANISO", "COMPOSITE", "FABRIC", "BARLAT", "HILL", "WTM", "VEGTER"}) if (n.find(w) != std::string::npos) return true;
                return false;
            }(k->name);
        });
        if (turned) led.mark(static_cast<int>(b), Cls::Dropped, "층마다의 재질 각(섹션 " + std::to_string(id) + " 의 ICOMP 1 — " + angles + ")은 starter 가 셸에서 읽지 않아 모든 층의 각이 0 이 된다. *PART_COMPOSITE 로 적은 각은 읽는다");
    }
    if (!narrow) return;
    for (const size_t j : rows) lineOf(b, j) = rowOf(cardcut::cut(lineNow(b, j), 20).f, 10);
    textOf(b)[0] = headOf(nameNow(b), 8);
    out_[b].whole = true;
    led.mark(static_cast<int>(b), Cls::Exact, std::string("표준 폭(10 칸)으로 적었다 — starter 는 LONG 카드의 층 각(ICOMP 1)을 한 줄에서 넷만 읽어 ") + (stack > 1 ? "다음 섹션을 찾지 못하고 멈춘다(오류 178)" : "다섯째 층부터 딴 각이 된다"));
    rewrites_.push_back(B(b).keyword + " 을 표준 폭으로(LONG 카드의 층 각 줄이 제대로 세어지게)");
}

// ── 절점 · 요소 줄 ──────────────────────────────────────────────────────────

// 줄의 낱말마다 [처음, 끝). 정수 칸 폭 w 로 잘랐을 때 어긋났나 — 앞에 빈 칸이 있거나, 한 칸에 낱말이 둘이거나, 칸을 넘는 낱말이 칸 끝에서 끝나지 않는다
// (칸이 꽉 차 붙어 쓴 번호는 칸 끝에서 끝난다)
static std::vector<std::pair<size_t, size_t>> wordsOf(const std::string& l) {
    std::vector<std::pair<size_t, size_t>> v;
    for (size_t p = l.find_first_not_of(" \t"); p != std::string::npos; p = l.find_first_not_of(" \t", p)) {
        const size_t q = std::min(l.find_first_of(" \t", p), l.size());
        v.push_back({p, q});
        p = q;
    }
    return v;
}
static bool shifted(const std::vector<std::pair<size_t, size_t>>& word, size_t w, bool gapOk) {
    size_t next = 0;                                  // 아직 쓰지 않은 첫 칸
    for (const auto& [p, q] : word) {
        const size_t a = p / w, b = (q - 1) / w;
        if (a < next || (!gapOk && a > next)) return true;
        if (a != b && q % w != 0) return true;
        next = b + 1;
    }
    return false;
}

// *NODE 한 줄이 어느 절점인가 — 표준 칸으로 읽은 것이 리더의 절점과 같으면 same, 칸이 밀렸으면 빈칸 낱말로 읽은 것. f 는 읽은 칸(번호 · 좌표 · TC · RC)
const Node* OrWriter::nodeLine(const std::string& l, int iw, std::vector<std::string>& f, bool& same) const {
    const int rw = realFieldWidth(iw);
    auto hit = [&](const std::vector<std::string>& c) -> const Node* {       // 네 칸이 모두 수(빈 칸은 0)인가 → 그 번호의 절점
        double v = 0;
        for (size_t k = 0; k < 4 && k < c.size(); ++k) if (!c[k].empty() && !carryover::realField(c[k], v)) return nullptr;
        return m_.node(static_cast<int>(intOf(c, 0)));
    };
    auto at = [&](const Node* n, const std::vector<std::string>& c) { return n && realOf(c, 1) == n->x && realOf(c, 2) == n->y && realOf(c, 3) == n->z; };
    std::vector<std::string> word;
    if (cards::commaCard(l)) word = cardcut::cut(l, 10).f;
    else {
        f.clear();
        for (size_t p = 0, k = 0; p < l.size() && k < 6; ++k) { const size_t w = static_cast<size_t>(k >= 1 && k <= 3 ? rw : iw); f.push_back(deckscan::trim(l.substr(p, w))); p += w; }
        for (const auto& [p, q] : wordsOf(l)) word.push_back(l.substr(p, q - p));
    }
    const Node *a = f.empty() ? nullptr : hit(f), *b = hit(word);
    same = at(a, f);
    if (cards::commaCard(l)) { f = word; same = at(b, word); a = nullptr; }     // 쉼표 줄은 starter 도 낱말로 읽는다
    else if (!same && (at(b, word) || !a)) f = word;
    else b = a;
    f.resize(std::max<size_t>(f.size(), 6));
    return b;
}

// 10 절점 사면체 — LS-DYNA 의 N8 · N9 · N10 은 변 2-4 · 3-4 · 1-4 의 중간절점이고(Vol_I R16 그림 19-31) starter 도 그렇게 읽는다(convertelements.cxx:131-145 의
// 돌림 + s10coor3.F IPERM). 다른 차례로 적힌 덱은 그대로면 중간절점이 다른 변에 붙는다(rc 0). 덱이 어느 변에 놓았는지는 좌표로 정한다(midorder::tet10Edges).
// 바꿨으면 참, 이미 맞거나 자리를 가를 수 없으면 거짓
bool OrWriter::tet10Order(std::vector<std::string>& tok) const {
    std::vector<Vector3D> p;
    for (size_t k = 0; k < 10; ++k) {
        long long id = 0;
        const Node* n = carryover::integralField(tok[k], id) ? m_.node(static_cast<int>(id)) : nullptr;
        if (!n) return false;
        p.emplace_back(n->x, n->y, n->z);
    }
    std::array<size_t, 6> at{};
    if (midorder::tet10Edges(p, at) != midorder::Tet10At::Other) return false;
    const std::vector<std::string> old(tok.begin() + 4, tok.begin() + 10);
    for (size_t k = 0; k < 6; ++k) tok[4 + at[k]] = old[k];
    return true;
}

// 모델에 담지 못한 요소(PID 없음 · 없는 절점 · 못 읽은 칸 · 겹친 번호)의 카드를 뺀다 — 까닭은 읽는 쪽이 대장에 적었다. 그대로 두면 starter 가 멈추거나
// (오류 402 · 78 · 79) 말없이 다른 값으로 읽는다. 남는 카드가 없으면 블록째 빼고 참
bool OrWriter::leaveOutLost(size_t b) {
    if (!lostIn(b)) return false;
    for (auto it = m_.reread.lower_bound(B(b).begin); it != m_.reread.end() && it->first < B(b).end; ++it) if (it->second.empty()) cutLines(b, {it->first});
    if (allCut(b)) { leaveOut(b, "none of its cards could be used"); return true; }
    rewrites_.push_back(B(b).keyword + " 옮길 수 없는 요소 카드 " + std::to_string(lostIn(b)) + " 개를 뺌");
    return false;
}

void OrWriter::meshLines(size_t b, Ledger& led) {
    const std::string& kw = B(b).keyword;
    const int iw = keywordFieldWidth(L()[B(b).begin], m_.deck.fieldWidth), rw = realFieldWidth(iw);
    auto pad = [](const std::string& t, int w) { return std::string(t.size() < static_cast<size_t>(w) ? static_cast<size_t>(w) - t.size() : 0, ' ') + t; };
    size_t bad = 0;
    if (kw == "*NODE") {
        // 리더가 읽은 절점이 정본이다 — 표준 칸으로 읽은 값이 그것과 다르면 읽은 값으로 다시 적는다. 두 번 적은 번호는 뒤의 것만 남긴다(starter 오류 56)
        size_t held = 0, twice = 0, joined = 0, lost = 0, left = 0;
        for (size_t j = B(b).begin + 1; j < B(b).end; ++j) {
            const auto re = m_.reread.find(j);
            const std::string& l = re == m_.reread.end() ? L()[j] : re->second;
            if (re != m_.reread.end() && l.empty()) { lineOf(b, j).clear(); ++lost; continue; }      // 못 읽은 줄
            if (cardcut::isCommentLine(l) || cardcut::isBlank(l)) continue;
            ++left;
            std::vector<std::string> f;
            bool same = false;
            const Node* n = nodeLine(l, iw, f, same);
            const int tc = f.size() > 4 ? static_cast<int>(realOf(f, 4)) : 0, rc = f.size() > 5 ? static_cast<int>(realOf(f, 5)) : 0;
            const bool fix = (tc > 0 && tc < 8) || (rc > 0 && rc < 8);
            if (!n) {                                  // 유리의 같은 자리 절점 — 남은 절점에 합쳤다
                const int id = static_cast<int>(intOf(f, 0));
                const auto to = m_.joined.find(id);
                if (to == m_.joined.end() || m_.joinedKept.count(id)) continue;
                if (fix) { held_[{tc, rc}].push_back(to->second); ++held; }
                lineOf(b, j).clear();
                ++joined;
                continue;
            }
            if (lastNode_.count(n->id) && lastNode_[n->id] != j) { lineOf(b, j).clear(); ++twice; continue; }
            if (fix) { held_[{tc, rc}].push_back(n->id); ++held; }
            if (same) continue;
            lineOf(b, j) = pad(std::to_string(n->id), iw) + newnoderefs::realField(n->x, rw) + newnoderefs::realField(n->y, rw) + newnoderefs::realField(n->z, rw);
            ++bad;
        }
        if (lost && !left) return leaveOut(b, "none of its lines could be read");
        if (twice || joined || lost) {
            std::vector<std::string>& t = textOf(b);
            t.erase(std::remove(t.begin() + 1, t.end(), std::string()), t.end());
            out_[b].whole = true;                      // 줄 자리가 밀렸다
        }
        if (lost) rewrites_.push_back("*NODE 읽지 못한 절점 줄 " + std::to_string(lost) + " 개를 뺌");
        if (joined) rewrites_.push_back("*NODE 유리의 같은 자리 절점 " + std::to_string(joined) + " 개를 뺌");
        if (twice) {
            led.leave(static_cast<int>(b), Cls::Approx, "", twice);      // 까닭은 읽는 쪽이 붙였다
            rewrites_.push_back("*NODE 두 번 적은 번호 " + std::to_string(twice) + " 개를 뺌");
        }
        if (held) led.mark(static_cast<int>(b), Cls::Exact, "절점 카드의 구속 칸(TC · RC " + std::to_string(held) + " 절점)을 *BOUNDARY_SPC_SET 으로 옮겼다");
    } else if (starts(kw, "*ELEMENT_SOLID") || starts(kw, "*ELEMENT_SHELL") || starts(kw, "*ELEMENT_TSHELL")) {      // 보는 읽는 쪽도 표준 칸으로만 읽는다 — 다시 적으면 빈 칸 뒤의 LOCAL 이 끝 풀림이 된다
        size_t turned = 0, blank = 0, tets = 0, prev = 0;     // prev — 앞 자료 줄의 낱말 수(두 줄 꼴은 「번호 파트」 다음 줄이 연결이다)
        for (size_t j = B(b).begin + 1; j < B(b).end; ++j) {
            const std::string& l = L()[j];
            if (cardcut::isCommentLine(l) || cardcut::isBlank(l) || isCut(b, j)) continue;
            const bool comma = cards::commaCard(l);                    // starter 도 낱말로 읽는다 — 고칠 때도 쉼표로 적는다
            const bool reals = l.find('.') != std::string::npos;       // 두께 · 각 줄은 실수 칸이고 빈 칸이 있을 수 있다
            const int w = reals ? rw : iw;
            const auto word = wordsOf(l);
            const bool off = !comma && shifted(word, static_cast<size_t>(w), reals);
            std::vector<std::string> tok;
            if (comma) tok = cardcut::cut(l, 10).f;
            else if (off) for (const auto& [p, q] : word) tok.push_back(l.substr(p, q - p));
            else for (size_t p = 0; p < l.size(); p += static_cast<size_t>(w)) tok.push_back(deckscan::trim(l.substr(p, static_cast<size_t>(w))));
            while (!off && !tok.empty() && tok.back().empty()) tok.pop_back();
            bool turn = false;
            if (kw == "*ELEMENT_SOLID" && !reals && prev == 2 && tok.size() == 10 && tet10Order(tok)) { turn = true; ++tets; }
            prev = tok.size();
            if (const auto t = tri_.find(j); t != tri_.end()) {       // starter 의 삼각은 넷째 = 셋째뿐이다 — 겹친 절점을 셋째 · 넷째로(감김은 그대로) · 빈 넷째는 셋째로(빈 칸이면 starter 가 죽는다)
                const int* q = m_.nodesOf(m_.elems[t->second]);
                tok.resize(std::max<size_t>(tok.size(), 6));
                const bool gone = intOf(tok, 5) <= 0;
                for (size_t k = 0; k < 4; ++k) if (const int v = q[std::min<size_t>(k, 2)]; intOf(tok, 2 + k) != v) { tok[2 + k] = std::to_string(v); turn = true; }
                blank += gone;
                turned -= gone;                                       // 아래에서 turn 으로 센다
            }
            if (!off && !turn) continue;
            std::string s;
            for (const auto& t : tok) {
                double v = 0;
                if (comma) s += (&t == &tok[0] ? "" : ",") + t;
                else s += pad(t.size() > static_cast<size_t>(w) && carryover::realField(t, v) ? newnoderefs::realField(v, w) : t, w);
            }
            lineOf(b, j) = s;
            bad += off;
            turned += turn;
        }
        if (tets) {
            turned -= tets;
            led.mark(static_cast<int>(b), Cls::Approx, "10 절점 사면체 " + std::to_string(tets) + " 개의 중간절점이 LS-DYNA 의 차례(N8 ~ N10 = 변 2-4 · 3-4 · 1-4 — Vol_I 그림 19-31)가 아니라 좌표대로 바로잡았다 — 덱도 고쳐야 한다. LS-DYNA 도 같은 차례로 읽는다");
            rewrites_.push_back(kw + " 10 절점 사면체 " + std::to_string(tets) + " 개의 중간절점 차례를 바꿈");
        }
        if (blank) {
            led.mark(static_cast<int>(b), Cls::Exact, "넷째 절점 칸이 비었거나 0 인 삼각 셸 " + std::to_string(blank) + " 개는 셋째 절점을 넷째에도 적었다");
            rewrites_.push_back(kw + " 삼각 셸 " + std::to_string(blank) + " 개의 넷째 절점을 채움");
        }
        if (turned) {
            led.mark(static_cast<int>(b), Cls::Exact, "겹친 절점이 셋째 · 넷째가 아닌 삼각 셸 " + std::to_string(turned) + " 개를 돌려 적었다");
            rewrites_.push_back(kw + " 삼각 셸 " + std::to_string(turned) + " 개의 절점 차례를 돌림");
        }
    }
    if (bad) {
        led.mark(static_cast<int>(b), Cls::Approx, "표준 칸(" + std::to_string(iw) + " 자)에 안 맞는 줄을 읽은 값대로 다시 적었다 — 덱 그대로는 starter 가 다른 값으로 읽거나 요소를 말없이 버린다");
        rewrites_.push_back(kw + " " + std::to_string(bad) + " 줄을 표준 칸으로");
    }
}

// 보의 끝 풀림과 옵션 카드 — starter 는 ORIENTATION 만 읽는다(재 봄 2026-12-23). 옵션 카드는 이름의 차례와 상관없이 설명서의 차례로 온다(Vol_I Card 2 ~ 10)
void OrWriter::beamNotes(size_t b, Ledger& led) {
    const std::string& kw = B(b).keyword;
    const auto d = dataOf(b);
    std::vector<std::pair<const char*, size_t>> opt;             // 읽히지 않는 옵션 카드 — 까닭 · 값을 적은 보의 수
    for (const auto& [o, what] : {std::pair<const char*, const char*>{"_THICKNESS", "단면 치수(THICKNESS)는 읽히지 않는다 — 섹션에 적은 단면으로 선다"}, {"_SECTION", "단면 치수(SECTION)는 읽히지 않는다 — 섹션에 적은 단면으로 선다"},
                                  {"_PID", "용접이 잇는 파트(PID)는 읽히지 않는다"}, {"_OFFSET", "축의 옮김(OFFSET)은 읽히지 않는다 — 두 절점을 잇는 축에 선다"}})
        if (kw.find(o) != std::string::npos) opt.emplace_back(what, 0);
    size_t freed = 0;
    for (auto i = beam_.lower_bound(B(b).begin); i != beam_.end() && i->first < B(b).end; ++i) {
        const auto f = beamCard(b, i->first);
        freed += intOf(f, 5) || intOf(f, 6) || intOf(f, 7) || intOf(f, 8);
        auto j = std::lower_bound(d.begin(), d.end(), i->first);
        for (auto& o : opt)
            if (++j < d.end()) {
                std::string l = L()[*j];
                std::replace(l.begin(), l.end(), ',', ' ');
                const auto w = wordsOf(l);
                double v = 0;
                o.second += std::any_of(w.begin(), w.end(), [&](const auto& p) { return !carryover::realField(l.substr(p.first, p.second - p.first), v) || v != 0; });
            }
    }
    if (freed) led.mark(static_cast<int>(b), Cls::Dropped, "보 " + std::to_string(freed) + " 개의 끝 풀림(RT1 · RR1 · RT2 · RR2)은 읽히지 않는다 — 힌지가 붙은 이음이 된다");
    for (const auto& [what, n] : opt) if (n) led.mark(static_cast<int>(b), Cls::Approx, "보 " + std::to_string(n) + " 개에 따로 적은 " + what);
}

// 2차 셸 · 20 절점 육면체 — 꼭짓점 요소로 내려 적는다. starter 는 8 절점 셸의 중간절점을 떼어 놓고, 6 절점 셸은 앞 네 절점으로 사각형을 만들고(말 없음),
// 20 절점 육면체는 거절한다(오류 402 · 100101)
void OrWriter::quadratic(size_t b, Ledger& led) {
    const std::string& kw = B(b).keyword;
    const bool shell = kw == "*ELEMENT_SHELL", h20 = kw == "*ELEMENT_SOLID_H20";
    if (!starts(kw, "*ELEMENT_SHELL") && kw != "*ELEMENT_SOLID" && !h20) return;
    const auto it = quad_.find(static_cast<int>(b));
    if (it == quad_.end() && !h20) return;
    const int iw = keywordFieldWidth(L()[B(b).begin], m_.deck.fieldWidth);
    auto corner = [&](uint32_t i) {                    // 꼭짓점 요소 한 줄
        const Elem& e = m_.elems[i];
        const int* q = m_.nodesOf(e);
        const int c = shapeCorners(e.shape);
        std::vector<int> n = {e.id, e.pid};
        n.insert(n.end(), q, q + c);
        if (c == 3) n.push_back(q[2]);
        std::string s;
        for (const int x : n) { const std::string t = std::to_string(x); s += std::string(t.size() < static_cast<size_t>(iw) ? static_cast<size_t>(iw) - t.size() : 0, ' ') + t; }
        return s;
    };
    size_t done = 0;
    if (shell) {                                       // 셸은 한 줄에 하나 — 선형 셸과 섞인 블록이라도 2차 요소의 줄만 바꾼다
        std::unordered_map<int, uint32_t> second;
        for (const uint32_t i : it->second) second.emplace(m_.elems[i].id, i);
        for (const size_t j : dataOf(b))
            if (const auto e = isCut(b, j) ? second.end() : second.find(static_cast<int>(intOf(cardcut::cut(L()[j], iw).f, 0))); e != second.end()) { lineOf(b, j) = corner(e->second); ++done; }
    } else if (it != quad_.end() && it->second.size() + lostIn(b) == B(b).items && (kw == "*ELEMENT_SOLID" || h20)) {
        std::vector<std::string> v = {"*ELEMENT_SOLID"};
        for (const uint32_t i : it->second) if (!flow_.count(m_.elems[i].pid)) v.push_back(corner(i));      // 흐르는 파트는 leaveOutFlow 가 말한다
        rewrite(b, v);
        done = it->second.size();
    }
    if (it == quad_.end() || done != it->second.size()) {
        led.mark(static_cast<int>(b), Cls::Dropped, "2차 요소가 다른 꼴과 섞였거나 읽지 못한 줄이 있어 꼭짓점 요소로 내려 적지 못했다");
        if (h20) {      // starter 가 읽지 못하는 카드라 남기면 파일째 거절당한다
            out_[b].keep = false;
            out_[b].note = "$ [export_solver] left out: " + kw + " (" + std::to_string(B(b).line) + ")";
        }
        return;
    }
    led.mark(static_cast<int>(b), Cls::Approx, "2차 요소 " + std::to_string(done) + " 개를 꼭짓점 요소로 내려 적었다 — 중간절점은 요소에서 떨어진다");
    rewrites_.push_back(kw + " 2차 요소 " + std::to_string(done) + " 개를 꼭짓점 요소로");
}

// 묶임이 사라지는 접촉은 못 옮김이지만 접촉 자체는 남긴다(rules 의 까닭)
bool OrWriter::stays(size_t b, const Ledger& led) const {
    const std::string& kw = B(b).keyword;
    const Rule* r = led.entries()[b].rule;
    return r && (r->cls == Cls::Exact || r->cls == Cls::Approx || (starts(kw, "*CONTACT_AUTOMATIC_") && kw.find("_TIE") != std::string::npos) || std::any_of(std::begin(kKeep), std::end(kKeep), [&](const char* k) { return kw == k; }));
}

// 정의가 어디에도 없는 변수를 쓰는 카드를 블록째 뺀다(사용자 결정 2026-12-23) — 남기면 starter 가 말없이 0 으로 읽는다. 규칙이 어차피 옮기지 않는 카드는 까닭에 이름만 보탠다
void OrWriter::undefinedCards(Ledger& led) {
    const auto& all = m_.deck.undefined;
    for (size_t b = 0; b < out_.size() && !all.empty(); ++b) {
        const auto rows = cardsOf(b);
        std::set<std::string> names;
        std::set<size_t> hit;
        for (auto it = all.lower_bound(B(b).begin); it != all.end() && it->first < B(b).end; ++it) {
            if (std::find(rows.begin(), rows.end(), it->first) == rows.end() && it->first != dataOf(b)[0]) continue;      // 둘째 벌부터의 제목 줄 — 첫 줄은 읽는 쪽이 ID 칸만 보았다
            names.insert(it->second.begin(), it->second.end());
            hit.insert(it->first);
        }
        if (names.empty()) continue;
        const int bi = static_cast<int>(b);
        const std::string why = kDeckFault + undefinedWhy(names);
        if (!stays(b, led)) { led.mark(bi, Cls::Dropped, why); continue; }
        const auto cards = cardGroups(b);
        const auto rest = std::count_if(cards.begin(), cards.end(), [&](const auto& c) { return std::none_of(c.begin(), c.end(), [&](size_t j) { return hit.count(j) != 0; }); });
        led.drop(bi, why + " — 이 카드를 옮기지 않았다" + (rest ? "(같은 블록의 다른 카드 " + std::to_string(rest) + " 장도 함께 빠졌다)" : ""));
        std::string ids;
        for (const auto& n : names) ids += (ids.empty() ? "" : ", ") + n.substr(0, n.find('('));
        leaveOut(b, "it uses parameters that are not defined: " + ids);
        undefined_[b] = names;
    }
    lostCurves(led);
}

// 변수 정의 — 값은 쓰인 자리에 이미 적었다(DeckParameters.cpp). starter 는 _MUTABLE · _NOECHO · _TYPE 을 거절하고, max · min · mod 를 0 으로 · 정수 나눗셈을 실수로 풀고,
// 인클루드마다 다른 지역 변수를 값 하나로 읽으며, 정의가 없는 변수는 말없이 0 으로 읽는다(재 봄 2026-12-23). 풀지 못한 참조가 남았을 때만 읽히는 꼴의 정의를 남긴다
void OrWriter::parameters(Ledger& led) {
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string& kw = B(b).keyword;
        if (B(b).begin == B(b).end || !starts(kw, "*PARAMETER") || kw == "*PARAMETER_DUPLICATION" || undefined_.count(b)) continue;
        const int bi = static_cast<int>(b);
        if (!m_.deck.parametersLeft) {
            leaveOut(b, "its values are written where they are used");
            led.mark(bi, Cls::Exact, "값을 쓰인 자리에 적었다 — 변수 정의는 파일에 남기지 않았다");
            led.wrote(bi, std::max<size_t>(B(b).items, 1));
        } else if (kw != "*PARAMETER" && kw != "*PARAMETER_LOCAL" && kw != "*PARAMETER_EXPRESSION" && kw != "*PARAMETER_EXPRESSION_LOCAL") {
            led.drop(bi, "starter 가 거절하는 변수 꼴이라 뺐다 — 푼 값은 쓰인 자리에 적었지만, 풀지 못한 참조가 이 변수를 쓰면 0 으로 읽힌다");
            leaveOut(b, "this kind of parameter card is not read");
        }
    }
}

// 접촉 카드(*PART_CONTACT · *PART_COMPOSITE_CONTACT) — 접촉 두께(OPTT)만 읽힌다(재 봄)
std::string OrWriter::contactCells(size_t b, size_t line) const {
    static const std::pair<size_t, const char*> cells[] = {{0, "FS"}, {1, "FD"}, {2, "DC"}, {3, "VC"}, {5, "SFT"}, {6, "SSF"}, {7, "CPARM8"}};
    const auto f = cut(b, line);
    std::string list;
    double v = 0;
    for (const auto& [at, name] : cells) if (numOf(f, at, v) && v != 0 && !(v == 1 && (at == 5 || at == 6))) list += (list.empty() ? "" : " · ") + std::string(name) + " " + deckscan::trim(f[at]);
    return list.empty() ? list : "starter 가 읽지 않는 칸이 있다 — " + list + "(접촉 두께 OPTT 만 읽힌다)";
}

// 옵션이 붙은 *PART — starter 는 (INERTIA 나 REPOSITION) · CONTACT · PRINT 의 차례로 적은 이름과 _AVERAGED 만 읽는다. 그 밖의 이름은 옵션 카드를 다음 파트로 읽는다(오류 178 — 재 봄)
void OrWriter::partOptions(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    const auto cards = kw == "*PART" ? std::vector<Card>() : partCards(b);
    if (cards.empty()) return;
    const int bi = static_cast<int>(b);
    auto has = [&](const char* o) { return kw.find(o) != std::string::npos; };
    std::string name = "*PART";
    for (const char* o : {"_INERTIA", "_REPOSITION", "_CONTACT", "_PRINT"}) if (has(o) && !(has("_INERTIA") && !std::strcmp(o, "_REPOSITION"))) name += o;
    for (const Card& c : cards) {
        size_t at = 2;                                 // 제목 · 번호 줄 다음
        if (has("_INERTIA")) at += c.all.size() > 2 && intOf(cut(b, c.all[2]), 4) == 1 ? 4 : 3;
        auto row = [&](const char* o) { const size_t i = at; if (!has(o)) return size_t{0}; ++at; return i < c.all.size() ? c.all[i] : size_t{0}; };
        if (const size_t j = row("_REPOSITION")) {
            if (const long long n = intOf(cut(b, j), 0)) led.mark(bi, Cls::Dropped, "CMSN " + std::to_string(n) + " — CAL3D · MADYMO 와의 이음은 옮겨지지 않는다");
            if (has("_INERTIA")) cutLines(b, {j});
        }
        if (const size_t j = row("_CONTACT")) if (const std::string why = contactCells(b, j); !why.empty()) led.mark(bi, Cls::Approx, why);
        row("_PRINT");
        if (const size_t j = row("_ATTACHMENT_NODES")) {
            cutLines(b, {j});
            led.mark(bi, Cls::Exact, "붙임 절점의 목록(ANSID)은 떼었다 — 없으면 강체의 절점을 모두 움직인다");
        }
        if (const size_t j = row("_FIELD")) {
            cutLines(b, {j});
            led.mark(bi, Cls::Dropped, "재질 축의 장(FIDBO " + deckscan::trim(cut(b, j)[0]) + ")은 옮겨지지 않는다 — 재질 카드의 축으로 풀린다");
        }
    }
    if (has("_AVERAGED")) led.mark(bi, Cls::Approx, "트러스 줄 전체의 평균 변형률이 아니라 요소마다의 변형률로 푼다");
    if (name == kw || kw == "*PART_AVERAGED") return;
    textOf(b)[0].replace(0, kw.size(), name);
    rewrites_.push_back(kw + " 를 " + name + " 로");
}

// *PART_COMPOSITE 의 층 — 빈 칸을 0 으로 채우고(한 줄에 층 둘인 꼴), 탄성 재질의 층은 탄소성 사본을 가리키게 한다
void OrWriter::composite(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    if (!starts(kw, "*PART_COMPOSITE")) return;
    const auto d = dataOf(b);
    const bool oneRow = kw.find("_LONG") != std::string::npos, solid = kw.find("_TSHELL") != std::string::npos;
    const bool contact = kw.find("_CONTACT") != std::string::npos;
    size_t k = 1;                                      // 제목 다음 — (OPTCARD) · 파트 카드 · (_CONTACT 카드) · 층
    if (k < d.size() && starts(deckscan::upper(deckscan::trim(L()[d[k]])), "OPTCARD")) {      // starter 가 거절한다(오류 100103 — 재 봄)
        cutLines(b, {d[k]});
        led.mark(static_cast<int>(b), Cls::Approx, "층마다의 두께 적분 규칙(IRPL " + std::to_string(intOf(cut(b, d[k]), 1)) + ")은 옮겨지지 않는다 — OPTCARD 줄을 뺐다");
        ++k;
    }
    if (double v = 0; !solid && k < d.size() && numOf(cut(b, d[k]), 2, v) && v != 0 && v != 1)
        led.mark(static_cast<int>(b), Cls::Approx, "starter 가 읽지 않는 칸이 있다 — SHRF " + deckscan::trim(cut(b, d[k])[2]) + "(가로 전단 보정 계수)");
    k += contact ? 2 : 1;
    if (contact && k <= d.size()) if (const std::string why = contactCells(b, d[k - 1]); !why.empty()) led.mark(static_cast<int>(b), Cls::Approx, why);
    const size_t first = k;
    std::string shear;
    const int w = width(b);
    auto fit = [](const std::string& t, int wide) {
        double v = 0;
        if (t.size() > static_cast<size_t>(wide) && carryover::realField(t, v)) return newnoderefs::realField(v, wide);
        return std::string(t.size() < static_cast<size_t>(wide) ? static_cast<size_t>(wide) - t.size() : 0, ' ') + t;
    };
    std::set<int> swapped;
    size_t filled = 0;
    for (; k < d.size(); ++k) {
        const auto f = cut(b, d[k]);
        std::string s;
        bool gap = false, swap = false;
        for (size_t a = 0; a < (oneRow ? 1u : 2u); ++a) {
            int mid = idOf(f, 4 * a);
            if (mid <= 0) continue;
            plies_[static_cast<int>(b)].insert(mid);
            if (!solid && elastic(mid)) {
                const Material& k = *material(mid);
                int& copy = plastic_[mid];
                if (!copy) {
                    std::string row;
                    copy = fresh(matIds_);
                    for (const double v : {k.ro, k.e, k.pr}) row += newnoderefs::realField(v, 10);
                    addCards({"*MAT_PIECEWISE_LINEAR_PLASTICITY", i10(copy) + row + fit("1.0e20", 10), i10(0), i10(0), i10(0)});
                }
                swapped.insert(mid);
                mid = copy;
                swap = true;
            }
            s += fit(std::to_string(mid), w);
            for (size_t c = 1; c < 4; ++c) {
                const std::string t = 4 * a + c < f.size() ? deckscan::trim(f[4 * a + c]) : std::string();
                gap = gap || t.empty();
                s += fit(t.empty() ? "0" : t, w);
            }
            if (oneRow) for (size_t c = 4; c < f.size(); ++c) s += fit(deckscan::trim(f[c]), w);
            if (double v = 0; oneRow && shear.empty() && numOf(f, 5, v) && v != 0 && v != 1) shear = deckscan::trim(f[5]);
        }
        if (s.empty() || (!gap && !swap)) continue;
        lineOf(b, d[k]) = s;
        filled += gap;
    }
    if (filled) rewrites_.push_back(kw + " " + std::to_string(filled) + " 줄의 빈 칸을 0 으로");
    if (!shear.empty()) led.mark(static_cast<int>(b), Cls::Approx, "starter 가 읽지 않는 칸이 있다 — 층의 SHRFAC " + shear);
    if (oneRow && contact) {                           // 두 옵션이 같이 붙은 이름은 거절당한다(오류 100210 — 재 봄) — 한 줄에 층 둘인 꼴로 적는다
        for (size_t i = first; i < d.size(); i += 2) {
            std::vector<std::string> v;
            for (size_t q = i; q < std::min(i + 2, d.size()); ++q) {
                auto f = cardcut::cut(lineNow(b, d[q]), w).f;
                f.resize(4, "0");
                for (auto& t : f) v.push_back(deckscan::trim(t).empty() ? "0" : deckscan::trim(t));
            }
            lineOf(b, d[i]) = rowOf(v, w);
            if (i + 1 < d.size()) cutLines(b, {d[i + 1]});
        }
        textOf(b)[0].replace(0, kw.size(), "*PART_COMPOSITE_CONTACT");
        rewrites_.push_back(kw + " 를 *PART_COMPOSITE_CONTACT 로");
    }
    for (const int mid : swapped) {
        led.mark(static_cast<int>(b), Cls::Exact, "탄성 재질 " + std::to_string(mid) + " 의 층은 항복 응력 1e20 인 탄소성 사본 " + std::to_string(plastic_[mid]) + " 을 쓴다 — 적층 섹션은 탄성 재질을 받지 않는다(오류 658)");
        rewrites_.push_back(kw + " 의 층 재질 " + std::to_string(mid) + " 를 탄소성 사본 " + std::to_string(plastic_[mid]) + " 로");
    }
}

// 이 재질을 쓰는 요소가 letters(kStops 의 글자) 가운데 있는가
bool OrWriter::usedBy(int mid, const char* letters) const {
    const auto u = uses_.find(mid);
    return u != uses_.end() && u->second.find_first_of(letters) != std::string::npos;
}

// *MAT_GENERAL_VISCOELASTIC(전단 Prony) → *MAT_HYPERELASTIC_RUBBER(N 0) — 장기 전단은 C10 = G∞/2, 부피 강성은 푸아송비로, 나머지 항은 그대로
void OrWriter::prony(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    if (kw != "*MAT_GENERAL_VISCOELASTIC") return;
    const auto rows = cardsOf(b);
    const int bi = static_cast<int>(b);
    if (rows.size() < 3) { led.mark(bi, Cls::Dropped, "이완 항이 카드에 없다"); return; }
    const auto c1 = cut(b, rows[0]), c2 = cut(b, rows[1]);
    const double k = realOf(c1, 2);
    double longG = 0, sumG = 0;
    std::vector<std::pair<double, double>> term;
    std::string no;                                    // 바꿔 쓰지 못하는 까닭
    if (intOf(c2, 0) || intOf(c2, 4)) no = "이완 곡선(LCID · LCIDK)";
    for (size_t r = 2; r < rows.size(); ++r) {
        const auto f = cut(b, rows[r]);
        const double g = realOf(f, 0), beta = realOf(f, 1);
        if (realOf(f, 2) != 0) no = "부피 이완(Ki)";
        if (L()[rows[r]].find('&') != std::string::npos) no = "변수로 적은 값";
        sumG += g;
        if (g != 0 && beta == 0) longG += g;
        else if (g != 0) term.push_back({g, beta});
    }
    if (no.empty() && (L()[rows[0]].find('&') != std::string::npos || k <= 0 || sumG <= 0)) no = "읽지 못한 값";
    if (no.empty() && term.size() > 12) no = "이완 항이 12 개를 넘는 것";       // Vol_II *MAT_077_H — 점탄성 카드는 12 장까지
    if (no.empty() && usedBy(static_cast<int>(intOf(c1, 0)), "scp")) no = usedBy(static_cast<int>(intOf(c1, 0)), "p") ? "입자(SPH)가 쓰는 재질" : "셸 파트가 쓰는 재질";       // 바꾼 꼴(LAW95)은 셸과 입자를 받지 않아 오류 3046 으로 멈춘다(재 봄)
    if (!no.empty()) {
        led.mark(bi, Cls::Dropped, no + "은(는) 옮길 칸이 없어 카드를 그대로 두었다 — starter 는 LAW42 로 풀어 전단 이완이 17 ~ 30 % 뻣뻣하고 부피 강성이 두 배쯤 된다(재 봄)");
        return;
    }
    const bool none = longG <= 0;
    if (none) longG = sumG * 1e-4;                     // C10 이 0 이면 정적 강성이 없다
    const int w = width(b);
    auto num = [&](double v) { return newnoderefs::realField(v, w); };
    std::vector<std::string> v = {"*MAT_HYPERELASTIC_RUBBER"};
    if (endsWith(B(b).keyword, "_TITLE")) { v[0] += "_TITLE"; v.push_back(L()[dataOf(b)[0]]); }
    const std::string id = std::to_string(intOf(c1, 0)), zero = std::string(static_cast<size_t>(w) - 1, ' ') + "0";
    v.push_back(std::string(static_cast<size_t>(w) - std::min(id.size(), static_cast<size_t>(w)), ' ') + id + num(realOf(c1, 1)) + num((3 * k - 2 * longG) / (6 * k + 2 * longG)) + zero + zero);
    v.push_back(num(longG / 2) + zero + zero + zero + zero + zero);
    for (const auto& [g, beta] : term) v.push_back(num(g) + num(beta));
    rewrite(b, v);
    led.mark(bi, Cls::Approx, "*MAT_HYPERELASTIC_RUBBER(N 0)로 바꿔 적었다 — 장기 전단 강성이 신후크 고무 식이 된다(작은 변형률에서 같다)");
    if (none) led.mark(bi, Cls::Approx, "장기 항(BETA 0)이 없어 순간 전단 강성의 0.0001 배를 장기 강성으로 넣었다");
    rewrites_.push_back(kw + " " + id + " 을 *MAT_HYPERELASTIC_RUBBER 로");
}

// *MAT_ADD_EROSION → /FAIL/GENE1 — 제외 번호(EXCL)는 읽히지 않아 그 번호를 적은 칸이 파손값이 되고, 곡선으로 준 SIGP1(음수)은 그 크기의 응력이 된다(재 봄 · fail_gene1_s.F:420-432)
// 덱에 없는 재질의 카드와 덱에 없는 곡선의 칸은 starter 가 말없이 지나친다 — 카드째 · 칸만 빼고 말한다. 손상 모형의 LCSDG · P1 · Q1 은 곡선이 없으면 멈춘다(오류 3000 · 2088 · 2089 — 모두 재 봄)
bool OrWriter::erosion(size_t b, Ledger& led) {
    if (bare(B(b).keyword) != "*MAT_ADD_EROSION") return true;
    static const char* const kNames[2][8] = {{"", "", "MXPRES", "MNEPS", "EFFEPS", "", "", ""}, {"MNPRES", "SIGP1", "SIGVM", "MXEPS", "EPSSH", "", "", ""}};      // 제외 번호가 있을 때 0 도 파손값인 칸(VOLEPS 의 0 은 늘 빼는 값이다)
    const int bi = static_cast<int>(b);
    const auto rows = cardsOf(b);
    const double excl = rows.empty() ? 0 : realOf(cut(b, rows[0]), 1);
    const long long idam = rows.size() < 3 ? 0 : intOf(cut(b, rows[2]), 0);
    if (const auto head = rows.empty() ? std::vector<std::string>() : cut(b, rows[0]); !rows.empty() && !unread(head, 0) && !material(idOf(head, 0)) && !matids::inUse(L()).count(idOf(head, 0))) {
        const std::string name = "재질 " + std::to_string(idOf(head, 0));
        bool open = false;                             // 번호를 풀지 못한 재질이 있다
        for (size_t k = 0; k < out_.size() && !open; ++k)
            if (starts(B(k).keyword, "*MAT_") && !starts(B(k).keyword, "*MAT_ADD_")) if (const auto r = cardsOf(k); !r.empty()) open = unread(cut(k, r[0]), 0);
        if (!open) {
            led.drop(bi, kDeckFault + name + " 이 덱에 없다 — 파손 기준을 뺐다(그대로면 starter 가 말없이 지나친다)");
            leaveOut(b, "its material is not in the deck");
            return false;
        }
        led.mark(bi, Cls::Approx, name + " 이 덱에 있는지 확인하지 못했다 — 번호를 풀지 못한 변수로 적은 재질이 있다");
    }
    struct CurveCell { size_t row, col; const char* name; bool negative, needed; };       // 음수일 때만 곡선인 칸 · 곡선이 없으면 starter 가 멈추는 칸
    std::vector<CurveCell> cells = {{1, 2, "SIGVM", true, false}, {1, 3, "MXEPS", true, false}, {2, 7, "LCREGD", false, false}};
    if (!idam) cells.insert(cells.end(), {{3, 5, "LCEPS12", false, false}, {3, 6, "LCEPS13", false, false}, {3, 7, "LCEPSMX", false, false}});
    if (idam > 0) cells.insert(cells.end(), {{2, 2, "LCSDG", false, true}, {2, 3, "ECRIT", true, false}, {2, 6, "FADEXP", true, false}, {3, 3, "LCSRS", false, false}});
    for (size_t r = 3; idam < 0 && r + 1 < rows.size() && r < 3 + 2 * static_cast<size_t>(-idam); r += 2) cells.insert(cells.end(), {{r, 1, "P1", false, true}, {r + 1, 2, "Q1", true, true}});
    for (const CurveCell& c : cells) {
        if (c.row >= rows.size()) continue;
        const auto f = cut(b, rows[c.row]);
        const double v = realOf(f, c.col);
        if (v == 0 || (c.negative && v > 0) || (excl != 0 && v == excl)) continue;
        const int id = std::abs(idOf(f, c.col));
        const std::string why = noCurve(id);
        if (why.empty() && curvesOpen_ && !curves_.count(id)) led.mark(bi, Cls::Approx, std::string(c.name) + " 의 곡선 " + std::to_string(id) + " 이 덱에 있는지 확인하지 못했다 — 번호를 풀지 못한 변수로 적은 곡선이 있다");
        if (why.empty()) continue;
        if (c.needed) {
            led.drop(bi, why + "(손상 모형 IDAM " + std::to_string(idam) + " 의 " + c.name + ") — 파손 기준을 뺐다(그대로면 starter 가 멈춘다)");
            leaveOut(b, "it uses a curve that is not in this file");
            return false;
        }
        setCell(b, rows[c.row], c.col, "0");
        led.mark(bi, Cls::Dropped, why + "(" + c.name + ") — 그 칸을 비웠다. 그대로 두어도 starter 는 말없이 지나친다");
    }
    std::string zero, unreadCells, lost;
    for (size_t r = 0; r < 2 && r < rows.size(); ++r) {
        const auto f = cut(b, rows[r]);
        for (size_t k = r ? 0 : 2; k < 8; ++k) {
            const double v = realOf(f, k);
            const std::string name = kNames[r][k];
            if (excl != 0 && v == excl && (r || k < 6)) setCell(b, rows[r], k, "0.0");
            else if (excl != 0 && v == 0 && name == "MNPRES") setCell(b, rows[r], k, "-1.0E-10");
            else if (excl != 0 && v == 0 && !name.empty()) zero += (zero.empty() ? "" : " · ") + name;
            else if (name == "SIGP1" && v < 0) {
                setCell(b, rows[r], k, "0.0");
                led.mark(bi, Cls::Dropped, "변형률 속도마다의 최대 주응력(SIGP1 — 곡선 " + std::to_string(-intOf(f, k)) + ")은 읽히지 않아 그 파손 조건을 뺐다 — 그대로면 곡선 번호가 파손 응력이 된다");
            }
        }
    }
    if (excl != 0) {
        setCell(b, rows[0], 1, "0.0");
        led.mark(bi, Cls::Exact, "제외 번호(EXCL " + real(excl) + ")를 적은 칸을 비웠다 — 그대로면 starter 가 그 번호를 파손값으로 읽는다");
        rewrites_.push_back("*MAT_ADD_EROSION " + std::to_string(intOf(cut(b, rows[0]), 0)) + " 의 제외 번호(EXCL)를 적은 칸을 빈 칸으로");
    }
    if (!zero.empty()) led.mark(bi, Cls::Dropped, "제외 번호(EXCL)가 있는 카드에서 0 으로 적은 파손 조건(" + zero + ")은 옮기지 못했다 — starter 는 0 을 조건이 없는 것으로 읽는다");
    if (rows.size() < 3) return true;
    if (idam) {                                        // 손상 모형 — 셋째 줄부터 뜻이 다르고, NCS 가 1 이하면 그 모형만 읽힌다(재 봄 · convertmats.cxx:7126-7400)
        static const char* const names[2][8] = {{"", "", "MXPRES", "MNEPS", "EFFEPS", "VOLEPS", "", ""}, {"MNPRES", "SIGP1", "SIGVM", "MXEPS", "EPSSH", "SIGTH", "IMPULSE", "FAILTM"}};
        std::string set;
        for (size_t r = 0; r < 2; ++r) {
            const auto f = cut(b, rows[r]);
            for (size_t k = 0; k < 8; ++k)
                if (const double v = realOf(f, k); *names[r][k] && v != 0 && v != excl) set += (set.empty() ? "" : " · ") + std::string(names[r][k]) + " " + deckscan::trim(f[k]);
        }
        const std::string model = "손상 모형(IDAM " + std::to_string(idam) + ")";
        if (!set.empty() && realOf(cut(b, rows[0]), 7) <= 1) led.mark(bi, Cls::Dropped, model + "과 함께 적은 파손 조건은 읽히지 않는다 — " + set + "(NCS 가 1 이하면 starter 는 손상 모형만 만든다)");
        led.mark(bi, Cls::Approx, model + "의 줄은 칸마다는 재지 않았다");
        return true;
    }
    const struct { size_t row, col; const char* name; bool criterion; } unseen[] = {{3, 0, "LCFLD", true}, {3, 3, "ENGCRT", true}, {3, 4, "RADCRT", false}, {4, 0, "DTEFLT", false}, {4, 1, "VOLFRAC", false}};
    for (const auto& u : unseen) {
        if (u.row >= rows.size()) break;
        const auto f = cut(b, rows[u.row]);
        if (realOf(f, u.col) != 0) (u.criterion ? lost : unreadCells) += ((u.criterion ? lost : unreadCells).empty() ? "" : " · ") + std::string(u.name) + " " + deckscan::trim(f[u.col]);
    }
    if (!lost.empty()) led.mark(bi, Cls::Dropped, "starter 가 읽지 않는 파손 조건이 있다 — " + lost);
    if (!unreadCells.empty()) led.mark(bi, Cls::Approx, "starter 가 읽지 않는 칸이 있다 — " + unreadCells);
    return true;
}

// `1,,2` → `1,0,2` — 첫 낱말이 숫자이고 빈 칸 말고는 모두 숫자인 줄만(제목 줄은 건드리지 않는다)
void OrWriter::freeBlanks(size_t b) {
    size_t n = 0;
    for (const size_t j : dataOf(b)) {
        const std::string l = lineNow(b, j);
        if (!cards::commaCard(l)) continue;
        std::vector<std::string> f;
        size_t p = 0;
        for (size_t q; (q = l.find(',', p)) != std::string::npos; p = q + 1) f.push_back(deckscan::trim(l.substr(p, q - p)));
        f.push_back(deckscan::trim(l.substr(p)));
        while (!f.empty() && f.back().empty()) f.pop_back();
        double v = 0;
        if (f.empty() || !carryover::realField(f[0], v)) continue;
        bool blank = f.size() < static_cast<size_t>(std::count(l.begin(), l.end(), ',')) + 1, ok = true;
        for (const auto& s : f) { if (s.empty()) blank = true; else ok = ok && carryover::realField(s, v); }
        if (!blank || !ok) continue;
        std::string s;
        for (const auto& t : f) s += (s.empty() ? "" : ",") + (t.empty() ? std::string("0") : t);
        lineOf(b, j) = s;
        ++n;
    }
    if (n) rewrites_.push_back(B(b).keyword + " " + std::to_string(n) + " 줄의 빈 쉼표 칸을 0 으로");
}

void OrWriter::renameContact(size_t b) {
    std::string kw = B(b).keyword;
    if (const std::string n = materialName(kw); n != kw) {     // 숫자 이름(*MAT_024)은 이름으로 — 규칙과 확인이 이름의 것이다
        textOf(b)[0].replace(0, kw.size(), n);
        rewrites_.push_back(kw + " 를 " + n + " 로");
        return;
    }
    if (!starts(kw, "*CONTACT_") || kw.find("TIEBREAK") != std::string::npos) return;     // 깨지는 묶음은 unbreakable 이 적었다
    if (const size_t th = kw.find("_THERMAL"); th != std::string::npos) {     // 열전달 카드(THRM 1)와 이름의 꼬리를 뗀다 — 기계 접촉만 남긴다
        const auto c = contactOf(b, false);
        if (!c.empty() && c[0].layoutKnown) {
            std::vector<std::string>& t = textOf(b);
            for (auto it = c[0].thrmLines.rbegin(); it != c[0].thrmLines.rend(); ++it) t.erase(t.begin() + *it);
            kw.erase(th, 8);
            rename(b, kw);
            rewrites_.push_back(B(b).keyword + " 의 열전달 카드를 떼어 " + kw + " 로");
        }
    }
    for (const auto& [from, to] : kRename) {
        if (!starts(kw, from)) continue;
        rename(b, to + kw.substr(std::strlen(from)));
        rewrites_.push_back(kw + " 를 " + to + kw.substr(std::strlen(from)) + " 로");
        return;
    }
}

// 다른 파트보다 터무니없이 단단한 재질(대개 단위가 다른 바닥)이 있나 — 벌점 강성이 두 쪽의 평균이면 부드러운 쪽 절점이 견디는 시간 간격이 요소의 것보다 √1000 배
// 넘게 짧아진다. 재질 앞머리가 RO · E 인 것만 본다. 있으면 그 재질 번호, 없으면 0
int OrWriter::stiffMaterial() const {
    std::set<int> used;
    for (const Elem& e : m_.elems)
        if (const auto p = m_.parts.find(e.pid); p != m_.parts.end() && p->second.kind != PartKind::Flow) used.insert(p->second.mid);
    double top = 0, light = 0, speed = 0;              // 가장 큰 E · 가장 작은 RO · 가장 큰 E/RO
    int mid = 0;
    for (const int id : used) {
        static const char* const kinds[] = {"*MAT_PLASTIC_KINEMATIC", "*MAT_RIGID", "*MAT_PIECEWISE_LINEAR_PLASTICITY"};
        const Material* k = material(id);
        if (!k || (!elastic(id) && std::none_of(std::begin(kinds), std::end(kinds), [&](const char* n) { return k->name == n; }))) continue;
        const double ro = k->ro, e = k->e;
        if (ro <= 0 || e <= 0) continue;
        if (e > top) { top = e; mid = id; }
        light = light == 0 ? ro : std::min(light, ro);
        speed = std::max(speed, e / ro);
    }
    return light > 0 && top / light > 1e3 * speed ? mid : 0;
}

// 벌점 접촉의 강성 — LS-DYNA 의 기본은 맞닿는 두 쪽의 작은 값이다(Vol_I *CONTROL_CONTACT PENOPT 1). 변환기는 SOFT 0 · 2 를 두 쪽의 평균(Istf 2)으로, SOFT 1 만
// 작은 값(Istf 4)으로 적는다(convertcontacts.cxx:575-618). 늘 1 로 바꾸지는 않는다 — 고무와 강체 공에서는 작은 값이 너무 물렀다(재 봄 — LS-DYNA 의 최대
// 내부 에너지 3946 에 평균 4259 · 작은 값 1264). 터무니없이 단단한 재질이 있을 때만 바꾼다 — 휴대폰 낙하 덱은 평균이면 바닥에 닿자마자 발산하고, 작은 값이면
// 내부 에너지 이력이 LS-DYNA 와 6 % 안이다
void OrWriter::softStiffness(size_t b, Ledger& led) {
    if (!starts(B(b).keyword, "*CONTACT_")) return;
    const std::string kw = nameNow(b);
    if ((!starts(kw, "*CONTACT_AUTOMATIC_") && !starts(kw, "*CONTACT_ERODING_")) || kw.find("_TIEBREAK") != std::string::npos || kw.find("_TIED") != std::string::npos) return;
    const auto c = contactOf(b, true);
    const bool known = !c.empty() && c[0].layoutKnown && c[0].cardLine[2] >= 0;
    const bool soft = known && !c[0].optLines.empty() && intOf(cardcut::cut(lineNow(b, B(b).begin + static_cast<size_t>(c[0].optLines[0])), width(b)).f, 0) == 1;
    if (soft) return;
    if (!stiff_ || !known) {
        led.mark(static_cast<int>(b), Cls::Approx, "접촉 강성이 두 쪽의 평균이 된다 — LS-DYNA 의 기본은 작은 쪽이다" + std::string(stiff_ ? "(재질 " + std::to_string(stiff_) + " 이 유난히 단단해 발산할 수 있다)" : ""));
        return;
    }
    std::vector<std::string>& t = textOf(b);
    int last = c[0].cardLine[2];                       // 선택 카드는 Card 4 · THRM · ORFR 뒤에 온다
    for (const auto* v : {&c[0].card4Lines, &c[0].thrmLines, &c[0].orfrLines}) if (!v->empty()) last = std::max(last, v->back());
    if (c[0].optLines.empty()) t.insert(t.begin() + last + 1, std::string(static_cast<size_t>(width(b)) - 1, ' ') + "1");
    else {
        std::string& a = t[static_cast<size_t>(c[0].optLines[0])];
        a = kw_setField(a, 0, width(b), "1");
    }
    out_[b].whole = true;                              // 줄이 늘었을 수 있다
    led.mark(static_cast<int>(b), Cls::Approx, "SOFT 를 1 로 적어 접촉 강성을 두 쪽의 작은 값으로 했다(LS-DYNA 의 기본) — 재질 " + std::to_string(stiff_) +
                                                   " 의 E 가 다른 파트보다 터무니없이 커서(단위를 확인한다) 평균이면 닿자마자 발산한다");
    rewrites_.push_back(kw + " 의 SOFT 를 1 로");
}

// ── 시간 곡선 ───────────────────────────────────────────────────────────────

// *DEFINE_CURVE 하나의 점 — 배율과 옮김을 걸었다
OrWriter::Curve OrWriter::curveOf(size_t b) const {
    Curve s;
    const auto rows = cardsOf(b);
    const auto c = cut(b, rows[0]);
    if (const double v = realOf(c, 2); v != 0) s.sfa = v;
    if (const double v = realOf(c, 3); v != 0) s.sfo = v;
    s.offa = realOf(c, 4);
    s.offo = realOf(c, 5);
    for (size_t r = 1; r < rows.size(); ++r) {
        const auto f = cardcut::cut(L()[rows[r]], 20).f;
        double x = 0, y = 0;
        if (!numOf(f, 0, x) || (!numOf(f, 1, y) && f.size() > 1 && !deckscan::trim(f[1]).empty())) { s.ok = false; break; }
        s.pt.push_back({s.sfa * (x + s.offa), s.sfo * (y + s.offo)});
    }
    if (s.sfa < 0) std::reverse(s.pt.begin(), s.pt.end());      // 가로축은 늘어나는 차례여야 한다(오류 156)
    s.ok = s.ok && !s.pt.empty();
    return s;
}

// 그 번호의 점으로 적은 곡선 — 없으면 -1(겹치면 앞의 것 — laterCards)
int OrWriter::curveAt(long long id) const {
    for (size_t b = 0; b < out_.size(); ++b)
        if (bare(B(b).keyword) == "*DEFINE_CURVE" && !cardsOf(b).empty() && intOf(cut(b, cardsOf(b)[0]), 0) == id) return static_cast<int>(b);
    return -1;
}

void OrWriter::timeCurves(Ledger& led) {
    const double end = end_;
    std::map<long long, size_t> curveBlock;
    std::map<size_t, long long> relax;                 // SIDR 1 동적 이완에서만 · 2 둘 다(Vol_I 130778)
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string kw = bare(B(b).keyword);
        const auto rows = cardsOf(b);
        if (rows.empty()) continue;
        if (kw != "*DEFINE_CURVE") continue;
        const auto c = cut(b, rows[0]);
        curveBlock.emplace(intOf(c, 0), b);
        if (const long long sidr = intOf(c, 1)) relax[b] = sidr;
    }
    auto gap = [](double x) { return std::max(std::fabs(x) * 1e-6, 1e-12); };
    // LS-DYNA 의 하중 · 강제 운동 곡선은 덮지 않는 시각에 0 이다(Vol_I 130899-130902) — OpenRadioss 는 양쪽 다 끝 두 점의 직선을 늘린다. 첫 점이 0 초보다 늦거나 해석 끝보다
    // 먼저 끝나면 0 인 점 둘을 잇고, 가로축을 birth 만큼 민 새 곡선을 하중에만 물린다. 덱의 곡선은 고치지 않는다 — 재질 · 표가 같이 쓰면 항복 응력이 0 이 된다(재 봄).
    // 새 번호 · 그대로 써도 되면 0 · 점을 읽지 못했으면 -1
    std::map<std::pair<size_t, double>, long long> made;
    auto renewed = [&](size_t cb, double birth) -> long long {
        const auto key = std::make_pair(cb, birth);
        if (const auto it = made.find(key); it != made.end()) return it->second;
        const Curve s = curveOf(cb);
        if (!s.ok) return made[key] = -1;
        const double first = s.pt.front().first, last = s.pt.back().first + birth;
        const bool head = first > gap(first), tail = !(end > 0 && last >= end);
        if (birth == 0 && !head && !tail) return made[key] = 0;
        const long long id = fresh(curveIds_);
        auto point = [](double x, double y) { return newnoderefs::realField(x, 20) + newnoderefs::realField(y, 20); };
        std::vector<std::string> v = {"*DEFINE_CURVE", i10(id) + i10(0)};
        if (head) for (const double x : {birth, birth + first - gap(first)}) v.push_back(point(x, 0));
        for (const auto& [x, y] : s.pt) v.push_back(point(x + birth, y));
        if (tail) for (const double x : {last + gap(last), last + std::max(gap(last), std::fabs(end - last)) + std::max(end, std::fabs(last)) + 1.0}) v.push_back(point(x, 0));
        addCards(v);
        return made[key] = id;
    };
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep) continue;
        const std::string kw = bare(B(b).keyword);
        const bool motion = starts(kw, "*BOUNDARY_PRESCRIBED_MOTION"), nodal = starts(kw, "*LOAD_NODE") || kw == "*LOAD_RIGID_BODY", face = kw == "*LOAD_SEGMENT_SET" || starts(kw, "*LOAD_SHELL_"),
                   one = kw == "*LOAD_BODY_X" || kw == "*LOAD_BODY_Y" || kw == "*LOAD_BODY_Z" || kw == "*LOAD_BODY_VECTOR" || starts(kw, "*LOAD_BODY_R") || kw == "*DAMPING_GLOBAL";      // 카드가 한 벌이다
        if (!motion && !nodal && !face && !one && kw != "*LOAD_SEGMENT") continue;
        const size_t col = motion ? 3 : nodal ? 2 : face ? 1 : 0;
        std::vector<Card> cards;
        if (motion || idPerCard(kw)) cards = cardsWithId(b);
        else for (const size_t r : cardsOf(b)) { cards.push_back({r, {r}}); if (one) break; }
        for (const Card& c : cards) {
            const size_t r = c.line;
            if (isCut(b, r)) continue;
            const auto f = cardcut::cut(lineNow(b, r), width(b)).f;
            const auto it = curveBlock.find(intOf(f, col));
            if (it == curveBlock.end()) continue;
            if (const auto dr = relax.find(it->second); dr != relax.end()) {
                const std::string id = std::to_string(it->first);
                if (dr->second == 2) led.mark(static_cast<int>(it->second), Cls::Dropped, "동적 이완에도 쓰는 곡선이다(SIDR 2) — 이완 단계는 옮기지 않았다");
                if (dr->second == 1) {
                    if (one) led.drop(static_cast<int>(b), "곡선 " + id + " 은 동적 이완에서만 쓴다(SIDR 1) — 본 해석에는 걸리지 않으므로 뺐다. 이완 단계는 옮기지 않는다");
                    else led.mark(static_cast<int>(b), Cls::Dropped, "곡선 " + id + " 은 동적 이완에서만 쓴다(SIDR 1) — 본 해석에는 걸리지 않으므로 그 줄을 뺐다. 이완 단계는 옮기지 않는다");
                    if (one) leaveOut(b, "its curve is for the dynamic relaxation phase only");
                    else cutLines(b, c.all);
                    continue;
                }
            }
            if (!out_[it->second].keep) continue;
            const double birth = motion ? std::max(realOf(f, 7), 0.0) : 0.0;
            const long long id = renewed(it->second, birth);
            if (id == 0) continue;
            const std::string from = std::to_string(it->first), to = std::to_string(id);
            if (id < 0) {
                led.mark(static_cast<int>(b), Cls::Approx, birth > 0 ? std::string("BIRTH 가 있는데 곡선을 읽지 못해 밀지 못했다 — OpenRadioss 는 가로축을 밀지 않는다")
                                                                     : "곡선 " + from + " 의 점을 읽지 못해 해석 시간을 다 덮는지 확인하지 못했다 — LS-DYNA 는 덮지 않는 시각에 0 이고 OpenRadioss 는 끝 두 점의 직선을 늘린다");
                continue;
            }
            setCell(b, r, col, to);
            led.mark(static_cast<int>(b), Cls::Exact, birth > 0 ? "BIRTH 만큼 뒤로 민 새 곡선 " + to + " 을 쓴다" : "곡선 " + from + " 이 해석 시간을 다 덮지 않아, 덮지 않는 시각에 0 을 이은 새 곡선 " + to + " 을 쓴다");
            rewrites_.push_back(kw + " 의 곡선 " + from + " 을 " + (birth > 0 ? "BIRTH 만큼 민" : "0 을 이은") + " 새 곡선 " + to + " 으로");
        }
        if (out_[b].keep && allCut(b)) leaveOut(b, "its curve is for the dynamic relaxation phase only");
    }
}

void OrWriter::addNodeSet(int sid, const std::string& title, const std::vector<int>& ids) {
    std::vector<std::string> v = {"*SET_NODE_LIST_TITLE", title, i10(sid)};
    for (size_t i = 0; i < ids.size(); i += 8) {
        std::string s;
        for (size_t k = i; k < std::min(i + 8, ids.size()); ++k) s += i10(ids[k]);
        v.push_back(s);
    }
    addCards(v);
}

// ── 그 밖의 뜻이 갈리는 자리 ─────────────────────────────────────────────────

// 깨지는 접착 → 깨지지 않는 묶음. 깨지는 값(Card 4)과 선택 카드는 뗀다 — 묶는 접촉(/INTER/TYPE2)은 Card 1 · 3 만 읽는다(convertcontacts.cxx:235-251 · 360-364)
void OrWriter::unbreakable(size_t b, Ledger& led) {
    const std::string kw = B(b).keyword;
    const int bi = static_cast<int>(b);
    if (kw == "*CONSTRAINED_TIED_NODES_FAILURE") {                       // NSID EPPF ETYPE(Vol_I 66274-66330) → NSID DOF TF
        const auto rows = cardsOf(b);
        if (rows.empty()) return;
        lineOf(b, rows[0]) = kw_setField(kw_setField(L()[rows[0]], width(b), width(b), "7"), 2 * width(b), width(b), "0");
        rename(b, "*CONSTRAINED_NODE_SET");
        if (rows.size() > 1) {
            out_[b].cut.assign(B(b).end - B(b).begin, 0);
            for (size_t k = 1; k < rows.size(); ++k) out_[b].cut[rows[k] - B(b).begin] = 1;
            led.mark(bi, Cls::Dropped, std::string(kDeckFault) + "카드가 여러 줄이다 — 묶음마다 키워드를 따로 적어야 한다(Vol_I 66343-66347). 첫 줄만 옮겼다");
        }
        rewrites_.push_back(kw + " 를 *CONSTRAINED_NODE_SET 으로");
        return;
    }
    const size_t at = kw.find("TIEBREAK");
    if (at == std::string::npos || !starts(kw, "*CONTACT_")) return;
    const auto c = contactOf(b, false);
    if (c.empty() || c[0].cardLine[2] < 0) {
        led.mark(bi, Cls::Dropped, std::string(kDeckFault) + "필수 카드(Card 1 ~ 3)가 모자라다");
        return leaveOut(b, "mandatory cards are missing");
    }
    // 붙은 두 쪽을 SURFA 한 칸에 적는 꼴 — 묶는 접촉은 두 쪽을 갈라 받는다. SURFB 가 비면 starter 가 멈추고(오류 1725), 같은 것을 두 번 적으면 절점마다
    // 두 번 묶여(경고 1179) 두 블록을 당긴 운동 에너지가 두 쪽 꼴과 20 % 달랐다(재 봄 — w13/exportint/t4)
    const bool oneSided = kw.find("SINGLE_SURFACE") != std::string::npos || kw.find("GENERAL") != std::string::npos;
    std::string name = oneSided ? kw.substr(0, at - 1) : kw.find("NODES") != std::string::npos ? "*CONTACT_TIED_NODES_TO_SURFACE_OFFSET" : "*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET";
    for (const char* tail : {"_MPP", "_ID"}) if (kw.find(tail, at) != std::string::npos) name += tail;
    rename(b, name);
    std::vector<std::string>& t = textOf(b);
    for (int k = static_cast<int>(t.size()) - 1; k > c[0].cardLine[2]; --k)         // 보통 접촉은 선택 카드를 읽는다
        if (!oneSided || std::find(c[0].optLines.begin(), c[0].optLines.end(), k) == c[0].optLines.end()) t.erase(t.begin() + k);
    rewrites_.push_back(kw + " 를 " + name + " 로");
}

namespace {
// 0 이 아닌 칸의 이름과 값 — 「G 500.0 · SIGF 1.0」
std::string listed(const std::vector<std::string>& f, std::initializer_list<std::pair<size_t, const char*>> names) {
    std::string s;
    for (const auto& [c, name] : names) if (realOf(f, c) != 0) s += (s.empty() ? "" : " · ") + std::string(name) + " " + deckscan::trim(f[c]);
    return s;
}
}  // namespace

// 077 가운데 starter 가 읽지 못하는 꼴 — 077_O 의 온도 곡선은 멈추고(179 · 3046), 077_H 의 THERML 은 곡선 번호를 상수로, 077_O 의 DATA 2 는 단축으로 읽는다(모두 재 봄, 2026-12-24)
std::string OrWriter::rubberStops(size_t b) const {
    const std::string kw = bare(B(b).keyword);
    const bool ogden = kw == "*MAT_OGDEN_RUBBER";
    if (!ogden && kw != "*MAT_HYPERELASTIC_RUBBER") return std::string();
    const auto rows = cardsOf(b);
    auto cells = [&](size_t r) { return r < rows.size() ? cut(b, rows[r]) : std::vector<std::string>(); };
    const auto head = cells(0);
    const long long n = intOf(head, 3);
    const bool extra = realOf(head, 2) < 0;
    const auto f = cells(extra ? 2 : 1), h = extra ? cells(1) : std::vector<std::string>();
    if (ogden && n < 0) return "상수를 온도 곡선으로 준 꼴(N " + std::to_string(n) + ")은 starter 가 멈춘다(오류 179 · 3046)";
    if (!ogden && n <= 0 && realOf(f, 6) != 0) return "상수를 온도 곡선으로 준 꼴(THERML " + deckscan::trim(f[6]) + ")은 starter 가 곡선 번호를 상수로 읽는다";
    const double data = realOf(f, 4);
    if (ogden && n > 0 && data != 0 && data != 1 && listed(h, {{1, ""}, {2, ""}, {3, ""}, {4, ""}}).empty())
        return "단축이 아닌 시험(DATA " + deckscan::trim(f[4]) + ")의 곡선은 starter 가 단축으로 읽거나(2) 멈춘다(3 — 오류 882)";
    return std::string();
}

// 0 인 시편 치수(SGL · SW · ST) — 곡선을 그대로 공칭 응력 – 변형률로 보고 1 을 적는다. 그대로면 181 · 183 은 강성이 수가 아닌 값이 되고 077 은 상수를 맞추지 못하거나 starter 가 돌아오지 않는다(재 봄)
void OrWriter::unitSpecimen(size_t b, size_t line, Ledger& led) {
    static const char* const names[] = {"SGL", "SW", "ST"};
    const auto f = cut(b, line);
    std::string zero;
    bool below = false;
    for (size_t c = 0; c < 3; ++c) {
        below = below || realOf(f, c) < 0;
        if (unread(f, c) || realOf(f, c) != 0) continue;
        setCell(b, line, c, "1.0");
        zero += (zero.empty() ? "" : " · ") + std::string(names[c]);
    }
    if (!zero.empty()) led.mark(static_cast<int>(b), Cls::Approx, "시편 치수(" + zero + ")가 0 이라 1.0 을 적었다 — 시험 곡선을 공칭 응력 – 공칭 변형률로 본다");
    if (below) led.mark(static_cast<int>(b), Cls::Dropped, std::string(kDeckFault) + "시편 치수(SGL · SW · ST)가 음수다 — starter 가 시험 곡선을 읽지 못한다");
}

// 027 · 077 — 상수를 시험 곡선에서 구하는 꼴은 starter 도 곡선에 맞춘다(/MAT/LAW69). 다만 027 의 시편 치수, PR 이 음수인 077 의 둘째 줄, 077_O 의 점성, 077 의 이완 곡선은
// 읽지 않고, 077_O 의 항이 여섯 쌍부터는 곡선과 딴판인 상수를 낸다(어긋남 200 ~ 700 %, 다섯까지는 1 % 아래 — 곡선 둘에 항 1 ~ 8 을 재 봄, 2026-12-24)
void OrWriter::rubber(size_t b, Ledger& led) {
    const int bi = static_cast<int>(b);
    const std::string kw = bare(B(b).keyword);
    const bool mooney = kw == "*MAT_MOONEY-RIVLIN_RUBBER", ogden = kw == "*MAT_OGDEN_RUBBER";
    const auto rows = cardsOf(b);
    auto cells = [&](size_t r) { return r < rows.size() ? cut(b, rows[r]) : std::vector<std::string>(); };
    const auto head = cells(0);
    size_t at = 1;                                     // 시편 치수나 상수의 줄
    if (!mooney && realOf(head, 2) < 0 && rows.size() > 1) {
        const std::string list = listed(cells(at), {{0, "TBHYS"}, {1, "LCBI"}, {2, "LCPL"}, {3, "WBI"}, {4, "WPL"}, {5, "D1"}, {6, "D2"}, {7, "D3"}});
        setCell(b, rows[0], 2, deckscan::trim(head[2]).substr(1));
        cutLines(b, {rows[at++]});
        rewrites_.push_back(B(b).keyword + " " + std::to_string(intOf(head, 0)) + " 의 음수 PR 을 양수로 적고 둘째 줄을 뺌");
        if (!list.empty()) led.mark(bi, Cls::Dropped, "PR 이 음수일 때의 둘째 줄은 starter 가 읽지 않는다 — " + list + (realOf(cells(1), 5) > 0 ? "(D1 대신 PR 로 부피 탄성 계수를 셈한다)" : ""));
    }
    const auto s = cells(at);
    if (mooney && intOf(s, 3) < 0) return;             // materialNeeds 가 말한다
    const bool fitted = mooney ? intOf(s, 3) != 0 : intOf(head, 3) > 0;
    if (fitted) led.mark(bi, Cls::Approx, "상수는 starter 가 시험 곡선에 맞춘다(/MAT/LAW69) — LS-DYNA 가 맞춘 값과 같지 않다. 어긋남은 starter 의 .out(AVERAGED ERROR OF FITTING)에 있고, 맞추지 못하면 오류 901 로 멈춘다");
    if (fitted && mooney) {
        auto one = [&](size_t c) { const double v = realOf(s, c); return v == 0 ? 1.0 : v; };
        const double length = one(0), area = one(1) * one(2);
        const bool open = unread(s, 0) || unread(s, 1) || unread(s, 2);
        if (length == 1 && area == 1 && !open) return;
        const int c = curveAt(intOf(s, 3));
        const Curve v = c < 0 ? Curve() : curveOf(static_cast<size_t>(c));
        if (open || v.pt.empty() || !v.ok || !(length > 0) || !(area > 0)) {
            led.mark(bi, Cls::Dropped, "starter 는 027 의 시편 치수(SGL · SW · ST)를 읽지 않는데 곡선을 치수로 나누지 못했다 — 힘이 응력으로 읽힌다");
            return;
        }
        const int made = fresh(curveIds_);
        const std::string id = std::to_string(made);
        std::vector<std::string> card = {"*DEFINE_CURVE", i10(made)};
        for (const auto& [x, y] : v.pt) card.push_back(newnoderefs::realField(x / length, 20) + newnoderefs::realField(y / area, 20));
        addCards(card);
        for (size_t k = 0; k < 3; ++k) setCell(b, rows[at], k, "1.0");
        setCell(b, rows[at], 3, id);
        led.mark(bi, Cls::Exact, "시험 곡선을 시편 치수(SGL · SW · ST)로 나눈 곡선 " + id + " 을 지어 물렸다 — starter 는 027 의 치수를 읽지 않아 힘을 응력으로 읽는다");
        rewrites_.push_back(B(b).keyword + " " + std::to_string(intOf(head, 0)) + " 의 시험 곡선을 시편 치수로 나눈 새 곡선 " + id + " 으로");
        return;
    }
    if (mooney) return;
    if (fitted) {
        if (intOf(s, 3) == 0 && !unread(s, 3)) led.mark(bi, Cls::Dropped, std::string(kDeckFault) + "시험 곡선 번호(LCID1)가 비어 있어 starter 가 오류 894 로 멈춘다");
        unitSpecimen(b, rows[at], led);
        if (ogden && intOf(head, 3) > 5) {
            setCell(b, rows[0], 3, "5");
            led.mark(bi, Cls::Approx, "항의 수를 N 5 로 줄였다(덱은 " + std::to_string(intOf(head, 3)) + ") — starter 는 여섯 쌍부터 곡선과 딴판인 상수를 낸다");
        }
        if (const double data = realOf(s, 4); data != 0 && (!ogden || data != 1)) {      // 077_O 의 2 · 3 이 여기까지 오면 이축 · 평면 곡선이 따로 있어 LCID1 은 단축이다(Vol_II 48115)
            setCell(b, rows[at], 4, ogden ? "1.0" : "0.0");
            led.mark(bi, Cls::Exact, "LCID1 은 단축 시험의 곡선이다 — DATA " + deckscan::trim(s[4]) + " 를 " + (ogden ? "1 로" : "0 으로") + " 적었다(그대로면 starter 가 다른 식을 맞춘다)");
        }
        if (const std::string l = listed(s, {{5, "LCID2"}}); !l.empty()) led.mark(bi, Cls::Dropped, "이완 곡선(" + l + ")은 starter 가 읽지 않는다 — 시간에 따른 이완이 사라진다");
    }
    const size_t first = at + (ogden && !fitted ? 2 : 1);
    std::string lost;
    for (size_t r = first; r < rows.size(); ++r) {
        std::string l = realOf(cells(r), ogden ? 0 : 2) == 0 ? "" : ogden ? listed(cells(r), {{0, "Gi"}, {1, "BETAi"}}) : listed(cells(r), {{2, "Gj"}, {3, "SIGFj"}});
        if (r == first) if (const std::string v = listed(cells(r), {{4, "VFLAG"}}); !v.empty()) l += (l.empty() ? "" : " · ") + v;
        if (!l.empty()) lost += (lost.empty() ? "" : " · ") + l;
    }
    if (!lost.empty()) led.mark(bi, Cls::Dropped, (ogden ? "점성 항은 starter 가 읽지 않는다 — " : "마찰 감쇠(Gj · SIGFj)와 순간 탄성을 기준으로 한 점탄성(VFLAG)은 starter 가 읽지 않는다 — ") + lost);
}

// 181 · 183 — 0 인 시편 치수 · 작은 KM. 181 은 폼의 푸아송비 · VISCO 0 의 점탄성 줄 · 되돌림의 에너지 손실도 본다(재질 조사 w13/expmat — one/s181f · probe/p055 · convertmats.cxx:6527)
void OrWriter::simplifiedRubber(size_t b, Ledger& led) {
    const int bi = static_cast<int>(b);
    const auto rows = cardsOf(b);
    if (rows.size() < 2) return;
    const auto f0 = cut(b, rows[0]), f1 = cut(b, rows[1]);
    unitSpecimen(b, rows[1], led);
    const bool foam = bare(B(b).keyword) == "*MAT_SIMPLIFIED_RUBBER/FOAM";
    const double km = realOf(f0, 2), pr = foam ? realOf(f1, 7) : 0;
    if (pr > 0 && pr < 0.49)     // Vol_II 95576-95583 — 폼(힐 식)
        led.mark(bi, Cls::Approx, "PR " + real(pr) + " 인 폼인데 starter 가 PR 을 읽지 않아 고무 식으로 푼다 — PR 0.2 인 한 요소를 1.9 배로 당기면 폭이 15 % 틀렸다(재 봄)");
    else {                       // starter 는 E(곡선의 가장 큰 기울기 × 신장비²)로 전단 계수를 세고, 9 KM < E 이면 KM 을 4E/9 로 올린다(hm_read_mat88.F90:570 · 677-688 · 경고 3109)
        auto one = [&](size_t i) { const double v = realOf(f1, i); return v == 0 ? 1.0 : v; };
        const int lc = curveAt(intOf(f1, 3));
        double e = 0;
        if (lc >= 0) {
            const Curve c = curveOf(static_cast<size_t>(lc));
            for (size_t i = 1; c.ok && i < c.pt.size(); ++i)
                if (const double dx = (c.pt[i].first - c.pt[i - 1].first) / one(0); dx > 0)
                    e = std::max(e, (c.pt[i].second - c.pt[i - 1].second) / (one(1) * one(2)) / dx * std::pow(1 + c.pt[i].first / one(0), 2));
        }
        if (e > 9 * km) led.mark(bi, Cls::Approx, "KM " + real(km) + " 이 곡선의 기울기에 견줘 작아 starter 가 부피 탄성 계수를 올린다(경고 3109 — 올린 값은 starter 의 .out 에 있다) — 부피가 변하는 만큼의 응력이 달라진다");
    }
    if (!foam) return;
    if (const auto u = rows.size() > 2 ? cut(b, rows[2]) : std::vector<std::string>(); !unread(u, 0) && intOf(u, 0) == 0 && realOf(u, 1) != 0 && realOf(u, 1) != 1)      // 되돌림 곡선(LCUNLD)이 있으면 쓰이지 않는다(Vol_II 95681)
        led.mark(bi, Cls::Dropped, "되돌릴 때의 에너지 손실(" + listed(u, {{1, "HU"}, {2, "SHAPE"}}) + ")은 starter 가 읽지 않는다 — 되돌림 곡선(LCUNLD)만 읽힌다");
    if (rows.size() > 3 && realOf(cut(b, rows[2]), 4) == 0) {      // VISCO 0 이면 LS-DYNA 는 Gi 줄을 쓰지 않는데 변환기는 /VISC/PRONY 를 짓는다
        std::vector<std::string>& t = textOf(b);
        for (size_t r = rows.size(); r-- > 3;) t.erase(t.begin() + static_cast<std::ptrdiff_t>(rows[r] - B(b).begin));
        out_[b].whole = true;
        led.mark(bi, Cls::Exact, "VISCO 0 이라 쓰이지 않는 Gi · BETAi 줄을 뺐다 — 그대로면 starter 가 점탄성을 켠다");
        rewrites_.push_back("*MAT_SIMPLIFIED_RUBBER/FOAM " + std::to_string(intOf(f0, 0)) + " 의 Gi · BETAi 줄을 뺌(VISCO 0)");
    } else if (const auto g = rows.size() > 3 ? cut(b, rows[3]) : std::vector<std::string>(); realOf(g, 2) != 0) {
        led.mark(bi, Cls::Dropped, "순간 탄성을 기준으로 한 점탄성(" + listed(g, {{2, "VFLAG"}}) + ")은 starter 가 읽지 않는다 — 보통 점탄성으로 푼다");
    }
}

// 어디서나 값이 1 인 곡선
int OrWriter::unitCurve() {
    if (!unitCurve_) {
        unitCurve_ = fresh(curveIds_);
        addCards({"*DEFINE_CURVE", i10(unitCurve_) + i10(0), newnoderefs::realField(-1.0e6, 20) + newnoderefs::realField(1.0, 20),
                  newnoderefs::realField(1.0e6, 20) + newnoderefs::realField(1.0, 20)});
    }
    return unitCurve_;
}

// 묶는 접촉을 starter 가 무엇으로 읽나(convertcontacts.cxx:193-251 · 재 봄, 2026-12-28)
//   두 면을 묶는 꼴 — 두께 × 두께 배율(SFSAT · SFSBT)의 합이 음수면 닿은 뒤에 묶는 /INTER/TYPE10 이 되어 떨어진 채로 묶은 두 쪽이 발산한다. 묶는 거리는 두께 × 강성 배율(SFSA · SFSB)의 합의 절반이다
//   절점 · 셸 모서리 · 점용접 보를 묶는 꼴 — 늘 /INTER/TYPE2 이고, 두 두께의 부호가 같을 때 그 합의 0.6 배가 묶는 거리다. 거리가 0 이면 starter 의 규칙이 정한다
// LS-DYNA 는 두께를 적으면 그 배율을 쓰지 않고(Vol_I 11-34), 묶는 거리는 두께의 합의 0.6 배다(11-124 주석 4 — 음수면 그 절댓값만, 양수면 대각선 5 % 와 견줘 큰 것). TYPE2 는 강성 배율을 쓰지 않는다. 그래서
// 두 면을 묶는 꼴은 두께 배율을 0 으로 적어 TYPE2 로 읽히게 하고, 강성 배율 1.2 로 묶는 거리를 0.6 배에 맞춘다
void OrWriter::tieCard(size_t b, Ledger& led) {
    const int bi = static_cast<int>(b);
    const auto c = contactOf(b, true);
    const bool whole = !c.empty() && c[0].cardLine[2] >= 0;
    const size_t at = whole ? B(b).begin + static_cast<size_t>(c[0].cardLine[2]) : 0;
    auto cells = [&](size_t line) { return cardcut::cut(lineNow(b, line), width(b)).f; };
    std::vector<std::string> f = whole ? cells(at) : std::vector<std::string>();
    const double sum = realOf(f, 2) + realOf(f, 3);
    const bool open = unread(f, 0) || unread(f, 1) || unread(f, 2) || unread(f, 3);
    double reach = realOf(f, 2) * realOf(f, 3) > 0 ? 0.6 * std::fabs(sum) : 0;
    if (starts(nameNow(b), "*CONTACT_SPOTWELD")) reach = 0;      // 이 이름에서는 두께를 보지 않는다
    if (nameNow(b).find("SURFACE_TO_SURFACE") != std::string::npos) {
        auto product = [&](size_t scale) { return realOf(f, scale) * realOf(f, 2) + realOf(f, scale + 1) * realOf(f, 3); };
        reach = std::fabs(product(0)) / 2;             // 빈 강성 배율은 0 으로 읽힌다
        if (whole && !open) {
            std::string what;
            if (product(4) < 0) {
                for (const size_t k : {4, 5}) setCell(b, at, k, "0.0");
                what = "SFSAT · SFSBT 를 0.0";
            }
            if (sum < 0 || (reach > 0 && reach < 0.6 * sum)) {      // 두께가 양수인데 강성 배율이 비면 starter 의 규칙(대각선 5 % 와 요소 두께)에 맡긴다
                for (const size_t k : {0, 1}) setCell(b, at, k, "1.2");
                what += std::string(what.empty() ? "" : " · ") + "SFSA · SFSB 를 1.2";
                reach = 0.6 * std::fabs(sum);
            }
            if (!what.empty()) rewrites_.push_back(B(b).keyword + " 의 " + what + " 로(처음부터 묶이고, 묶는 거리가 두께의 합의 0.6 배가 되게)");
        }
    }
    if (B(b).keyword.find("_FAILURE") != std::string::npos && whole)
        if (const std::string l = listed(cells(B(b).begin + static_cast<size_t>(c[0].cardLine[1])), {{0, "FS"}, {1, "FD"}}); !l.empty())
            led.mark(bi, Cls::Dropped, "깨지는 응력(" + l + ")은 옮기지 못한다 — 깨지지 않는 묶음이 된다");
    if (B(b).keyword.find("TIEBREAK") != std::string::npos) return;      // 규칙의 까닭이 다 말한다
    char distance[32];
    std::snprintf(distance, sizeof distance, "%.4g", reach);
    led.mark(bi, Cls::Approx, (reach > 0 ? "묶는 거리는 이 카드의 두께에서 셈한 " + std::string(distance) + " 이고" : std::string("묶는 거리는 OpenRadioss 규칙(대각선 5 % 와 두께 0.6 배 가운데 큰 것)으로 정해지고")) +
                              ", 묶인 절점에 질량이 조금 더해진다(잰 휴대폰 낙하 덱에서 움직이는 질량의 4 %)");
}

void OrWriter::otherNotes(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    const auto rows = cardsOf(b);
    const int bi = static_cast<int>(b);
    if (rows.empty()) return;
    if (starts(kw, "*MAT_")) materialNeeds(b, led);
    if (endsWith(B(b).keyword, "_ID") && (starts(kw, "*BOUNDARY_") || idPerCard(kw))) {      // ID 줄 하나에 카드가 여럿 — starter 는 ID 줄과 카드가 번갈아 온다고 읽어 둘째 카드를 말없이 잃는다(재 봄)
        const auto cards = cardsWithId(b);
        if (std::any_of(cards.begin(), cards.end(), [](const Card& c) { return c.all.front() == c.line; })) {
            for (const Card& c : cards) if (c.all.front() != c.line) cutLines(b, {c.all.front()});
            rewrites_.push_back(B(b).keyword + " 의 ID 줄을 떼고 " + dropOption(b, "_ID") + " 로");
        }
    }
    if (starts(kw, "*BOUNDARY_SPC_")) {
        const auto cards = cardsWithId(b);
        if (B(b).keyword.find("_BIRTH_DEATH") != std::string::npos) {      // starter 는 켜고 끄는 시각을 읽지 않는다 — 늘 켜진 것만 보통 구속으로 적는다
            for (const Card& c : cards) {
                const auto f = c.all.back() == c.line ? std::vector<std::string>() : cut(b, c.all.back());
                const double birth = realOf(f, 0), death = realOf(f, 1);
                const bool on = birth <= 0 && (death == 0 || death >= 1e20 || (end_ > 0 && death >= end_));
                if (on && c.all.back() != c.line) cutLines(b, {c.all.back()});
                if (on) continue;
                cutLines(b, c.all);
                led.mark(bi, Cls::Dropped, "켜고 끄는 시각(BIRTH " + real(birth) + " · DEATH " + real(death) + ")이 있는 구속은 옮기지 못한다 — starter 는 그 칸을 읽지 않고 늘 붙잡는다");
            }
            rewrites_.push_back(B(b).keyword + " 를 " + dropOption(b, "_BIRTH_DEATH") + " 로");
            if (allCut(b)) return leaveOut(b, "it is switched on and off in time");
        }
        for (const Card& c : cards)
            if (const long long cid = intOf(cut(b, c.line), 1); cid > 0 && !coords_.count(cid) && !isCut(b, c.line)) {
                led.mark(bi, Cls::Dropped, std::string(kDeckFault) + "둘째 칸(CID)의 좌표계 " + std::to_string(cid) + " 이 덱에 없다. 매뉴얼의 칸은 NID/NSID · CID · DOFX · DOFY · DOFZ · DOFRX · DOFRY · DOFRZ 다(Vol_I *BOUNDARY_SPC) — CID 를 빠뜨려 한 칸 밀렸는지 본다. 짐작해 옮기지 않았다(그대로면 starter 가 오류 137 로 멈춘다)");
                return leaveOut(b, "coordinate system " + std::to_string(cid) + " is not in the deck");
            }
    } else if (starts(kw, "*BOUNDARY_PRESCRIBED_MOTION")) {
        for (const Card& c : cardsWithId(b)) {
            const auto f = cut(b, c.line);
            if (kw == "*BOUNDARY_PRESCRIBED_MOTION_NODE" && follower_.count(intOf(f, 0)))
                led.mark(bi, Cls::Dropped, "절점 " + std::to_string(intOf(f, 0)) + " 는 *CONSTRAINED_INTERPOLATION 의 종속 절점이다 — OpenRadioss 는 거기 건 강제 운동을 다른 절점에 전하지 않아 모델이 움직이지 않는다(재 봄). 독립 절점의 세트에 걸어야 한다");
            const long long dof = std::llabs(intOf(f, 1)), vad = intOf(f, 2);
            if (dof >= 9 || vad > 3 || (vad == 3 && kw != "*BOUNDARY_PRESCRIBED_MOTION_RIGID")) {
                cutLines(b, c.all);
                led.mark(bi, Cls::Dropped, dof >= 9 ? "DOF " + std::to_string(intOf(f, 1)) + "(돌림 축을 옮긴 운동 · 면을 따라가는 운동)은 starter 가 말없이 버린다(재 봄) — 뺐다"
                                                    : "VAD " + std::to_string(vad) + " 은 starter 가 말없이 건너뛴다(convertbcs.cxx:307-308 · 338-339) — 뺐다");
                continue;
            }
            if (vad == 3) led.mark(bi, Cls::Approx, "VAD 3(변위로 본 속도)은 보통 속도로 읽힌다(convertbcs.cxx:330-336)");
            if (dof != 4 && dof != 8 && intOf(f, 5)) {      // VID 는 DOF 4 · 8 에만 쓴다(Vol_I) — starter 는 늘 그 축으로 돌린다
                setCell(b, c.line, 5, "0");
                led.mark(bi, Cls::Exact, "DOF " + std::to_string(intOf(f, 1)) + " 에는 쓰이지 않는 VID 를 0 으로 적었다 — 그대로면 starter 가 그 벡터의 축으로 돌린다");
            }
        }
        if (allCut(b)) return leaveOut(b, "this kind of motion is not read");
    } else if (starts(kw, "*DAMPING_PART_STIFFNESS")) {
        double dt2ms = 0;
        for (size_t k = 0; k < out_.size(); ++k)
            if (!modelOnly_ && B(k).keyword == "*CONTROL_TIMESTEP") if (const auto c = cardsOf(k); !c.empty()) dt2ms = realOf(cut(k, c[0]), 4);
        for (const size_t r : rows)
            if (realOf(cut(b, r), 1) > 0)
                led.mark(bi, dt2ms == 0 ? Cls::Dropped : Cls::Approx,
                         dt2ms == 0 ? "COEF 가 양수면 Beta 가 COEF · |DT2MS| 인데 DT2MS 가 0 이라 감쇠가 0 이 된다(convertdampings.cxx:213-226)"
                                    : "COEF 가 양수면 Beta 가 COEF · |DT2MS| 로 바뀐다 — LS-DYNA 의 임계 감쇠 비와 다르다(convertdampings.cxx:213-226)");
    } else if (kw == "*INITIAL_VELOCITY") {
        if (rows.size() > 2 && intOf(cut(b, rows[0]), 1)) {
            const auto f = cut(b, rows[2]);
            for (size_t k = 0; k < f.size(); ++k)
                if (realOf(f, k) != 0) { led.mark(bi, Cls::Dropped, "NSIDEX 절점의 속도(셋째 카드)는 읽히지 않는다 — 그 절점의 초기 속도가 0 이 된다"); break; }
        }
    } else if (kw == "*CONSTRAINED_INTERPOLATION") {
        const std::string d0 = rows.size() > 1 ? deckscan::trim(cut(b, rows[1]).size() > 1 ? cut(b, rows[1])[1] : std::string()) : std::string();
        double w0 = 0;
        bool same = true, dof = true;
        for (size_t r = 1; r < rows.size(); ++r) {
            const auto f = cut(b, rows[r]);
            double w = realOf(f, 2);
            if (w == 0) w = 1;
            if (r == 1) w0 = w;
            same = same && w == w0;
            dof = dof && deckscan::trim(f.size() > 1 ? f[1] : std::string()) == d0;
            for (size_t k = 3; k < std::min<size_t>(f.size(), 8); ++k) same = same && (realOf(f, k) == 0 || realOf(f, k) == w);
        }
        if (!same) led.mark(bi, Cls::Approx, "절점마다 다른 무게(TWGHT · RWGHT)는 읽히지 않는다 — 모든 절점이 같은 무게가 된다(convertconstrainedinterpolations.cxx:163-170)");
        if (!dof) led.mark(bi, Cls::Approx, "절점마다 다른 IDOF 는 읽히지 않는다 — 첫 줄의 것만 쓰인다(convertconstrainedinterpolations.cxx:143-160)");
    } else if (kw == "*CONSTRAINED_NODE_SET") {
        for (const size_t r : rows)
            if (const long long d = intOf(cut(b, r), 1); d < 1 || d > 7) {
                led.mark(bi, Cls::Dropped, d == 8 ? std::string("DOF 8(압전 재질의 전위)은 옮기지 못한다") : std::string(kDeckFault) + "DOF " + std::to_string(d) + " 는 매뉴얼의 값이 아니다(1 x · 2 y · 3 z · 4 xy · 5 yz · 6 zx · 7 xyz — Vol_I *CONSTRAINED_NODE_SET). 짐작해 옮기지 않았다(그대로면 starter 가 구속이 하나도 없는 /RLINK 를 말없이 만든다)");
                return leaveOut(b, "DOF " + std::to_string(d) + (d == 8 ? " is an electric potential" : " is not a manual value"));
            }
    } else if (kw == "*MAT_ADD_THERMAL_EXPANSION") {
        for (const size_t r : rows) {
            if (intOf(cut(b, r), 1) != 0) continue;
            lineOf(b, r) = kw_setField(L()[r], width(b), width(b), std::to_string(unitCurve()));      // 상수 팽창(LCID 0)은 곡선 0 으로 옮겨져 팽창이 사라진다
            led.mark(bi, Cls::Approx, "상수 팽창 계수(LCID 0)를 값이 1 인 곡선 " + std::to_string(unitCurve_) + " 에 물렸다 — 그대로는 팽창이 말없이 사라진다");
        }
    } else if (kw == "*MAT_PLASTICITY_COMPRESSION_TENSION" && rows.size() > 1) {      // 속도 배율 곡선을 한쪽만 적으면 starter 가 없는 쪽을 곡선 0 으로 찾다 멈춘다(오류 126)
        const auto f = cut(b, rows[1]);
        const bool c = intOf(f, 2) == 0, t = intOf(f, 3) == 0;
        if (c != t && !unread(f, 2) && !unread(f, 3)) {
            setCell(b, rows[1], c ? 2 : 3, std::to_string(unitCurve()));
            led.mark(bi, Cls::Exact, std::string("빈 ") + (c ? "LCSRC" : "LCSRT") + " 에 값이 1 인 곡선 " + std::to_string(unitCurve_) + " 을 적었다 — starter 는 속도 배율 곡선이 한쪽만 있으면 멈춘다(오류 126)");
        }
    } else if (kw == "*MAT_COHESIVE_MIXED_MODE") {
        if (rows.size() > 1 && realOf(cut(b, rows[1]), 5) == 0) {     // GAMMA 의 기본은 1 인데 변환기는 2 를 넣는다
            lineOf(b, rows[1]) = kw_setField(L()[rows[1]], 5 * width(b), width(b), "1.0");
            led.mark(bi, Cls::Exact, "GAMMA 의 LS-DYNA 기본값 1.0 을 적었다(변환기 기본은 2)");
        }
    } else if (kw == "*MAT_MOONEY-RIVLIN_RUBBER" || kw == "*MAT_OGDEN_RUBBER" || kw == "*MAT_HYPERELASTIC_RUBBER") {
        rubber(b, led);
    } else if (kw == "*MAT_SIMPLIFIED_RUBBER/FOAM" || kw == "*MAT_SIMPLIFIED_RUBBER_WITH_DAMAGE") {
        simplifiedRubber(b, led);
    } else if (kw == "*MAT_HILL_3R") {
        led.mark(bi, Cls::Dropped, "셸의 두께 방향 적분점이 1 이 되어 굽힘 강성이 사라진다(convertprops.cxx:1656 · 재 봄) — 굽힘이 있으면 *MAT_037 로 바꿔 쓴다");
        if (realOf(cut(b, rows[0]), 4) == 2) led.mark(bi, Cls::Dropped, "HR 2(지수 경화)의 곡선을 변환기가 짓지 않는다(convertmats.cxx:6214)");
    } else if (starts(kw, "*ELEMENT_BEAM")) {
        beamNotes(b, led);
    } else if (starts(kw, "*LOAD_BODY_R")) {
        spin(b, rows[0], led);
    } else if (kw == "*CONSTRAINED_GENERALIZED_WELD_SPOT") {     // 빈 칸은 앞에서 읽은 값을 물려받는다(convertrigids.cxx:493-513) — 빈 SS 가 SN 이 되고, 둘 다 비면 용접이 처음부터 없다(엔진으로 재 봄 2026-12-26)
        for (const Card& c : cardsWithId(b))
            if (const auto f = cut(b, c.all.back()); c.all.back() != c.line)
                for (size_t k = 2; k < 6; ++k) if (k >= f.size() || cardcut::isBlank(f[k])) setCell(b, c.all.back(), k, "0.0");
    } else if (starts(kw, "*DEFINE_ELEMENT_DEATH_")) {
        if (endsWith(B(b).keyword, "_TITLE")) {        // 제목이 붙은 이름은 말없이 버려진다(재 봄)
            cutLines(b, {dataOf(b)[0]});
            rewrites_.push_back(B(b).keyword + " 의 제목을 떼고 " + dropOption(b, "_TITLE") + " 로");
        }
        for (const size_t r : rows)
            if (realOf(cut(b, r), 1) == 0) {
                cutLines(b, {r});
                led.mark(bi, Cls::Dropped, "지우는 시각(TIME)이 0 인 줄은 뺐다 — starter 는 그 요소를 지우지 않는다");
            }
        if (allCut(b)) leaveOut(b, "its death time is zero");
    } else if (starts(kw, "*RIGIDWALL_PLANAR")) {
        for (const size_t r : headsOf(b, rows, 0))
            if (const double fric = r + 1 < rows.size() ? realOf(cut(b, rows[r + 1]), 6) : 0; fric == 2 || fric == 3)
                led.mark(bi, Cls::Dropped, "FRIC " + real(fric) + "(닿은 절점을 벽에 용접한다)의 용접은 옮겨지지 않는다 — 튀어 떨어질 수 있는 " + (fric == 2 ? "마찰 없는 벽" : "미끄러지지 않는 벽") + "이 된다");
    } else if (kw == "*MAT_PIECEWISE_LINEAR_PLASTICITY") {
        const auto f = rows.size() > 1 ? cut(b, rows[1]) : std::vector<std::string>(), eps = rows.size() > 2 ? cut(b, rows[2]) : std::vector<std::string>();
        bool table = intOf(f, 2) != 0;
        for (size_t k = 0; k < eps.size(); ++k) table = table || realOf(eps, k) != 0;
        if (intOf(f, 3) && !table) led.mark(bi, Cls::Dropped, "변형률 속도 곡선(LCSR " + std::to_string(intOf(f, 3)) + ")은 LCSS 나 EPS 표가 있을 때만 읽힌다 — 항복이 속도를 따라 커지지 않는다");
    } else if (kw == "*MAT_PLASTIC_KINEMATIC") {
        if (realOf(cut(b, rows[0]), 6) < 1) led.mark(bi, Cls::Approx, "BETA 가 1 보다 작으면 솔리드에서 이동 경화가 사라진다(엔진의 솔리드 LAW44 에 없다)");
    } else if (kw == "*INITIAL_STRESS_SOLID") {
        const auto f = cut(b, rows[0]);
        const long long eid = intOf(f, 0), nint = std::max(1LL, intOf(f, 1));
        for (const Elem& e : m_.elems) {
            if (e.family != Family::Solid || e.id != eid) continue;
            const auto p = m_.parts.find(e.pid);
            if (p == m_.parts.end()) break;
            const auto sc = m_.sections.find(p->second.secid);
            const int ef = sc == m_.sections.end() ? 0 : sc->second.elform;
            const bool full = ef == 2 || ef == 3 || ef == -1 || ef == -2;
            if (elastic(p->second.mid)) {
                led.mark(bi, Cls::Dropped, "탄성 재질 솔리드의 초기 응력은 받는다고 적고 0 으로 푼다(재 봄) — 뺐다");
                out_[b].keep = false;
            } else if (full != (nint > 1)) {
                led.mark(bi, Cls::Dropped, "적분점 수(NINT " + std::to_string(nint) + ")가 요소 식과 달라 starter 가 오류 695 로 멈춘다 — 뺐다");
                out_[b].keep = false;
            } else led.mark(bi, Cls::Approx, "편차 응력만 실리고 압력은 사라진다(재 봄)");
            break;
        }
        if (!out_[b].keep) out_[b].note = "$ [export_solver] left out: " + B(b).keyword + " (" + std::to_string(B(b).line) + ")";
    } else if (kw == "*HOURGLASS" || kw == "*CONTROL_HOURGLASS") {
        for (const size_t r : kw == "*HOURGLASS" ? rows : std::vector<size_t>{rows[0]}) {
            const long long ihq = intOf(cut(b, r), kw == "*HOURGLASS" ? 1 : 0);
            led.mark(bi, Cls::Approx, ihq >= 1 && ihq <= 3 ? "IHQ " + std::to_string(ihq) + " 은 Isolid 1 이 된다"
                                  : ihq == 4 || ihq == 5 ? "IHQ " + std::to_string(ihq) + " 은 Isolid 5 가 된다"
                                  : ihq == 6 || ihq == 7 ? "IHQ " + std::to_string(ihq) + " 은 Isolid 24 가 된다"
                                                         : "IHQ " + std::to_string(ihq) + " 은 요소 식을 바꾸지 않는다");
        }
    } else if (kw == "*MAT_RIGID") {
        // CMO ±2 는 구속점이 무게중심이 아니라 XSPC · YSPC · ZSPC(또는 SPCNID)다(Vol_II 24383). 변환기는 ±1 만 보아 구속이 말없이 사라진다(convertrigids.cxx:230)
        const auto f = rows.size() > 1 ? cut(b, rows[1]) : std::vector<std::string>();
        const double cmo = realOf(f, 0);
        if (std::fabs(cmo) != 2) return;
        static const char* const code[8] = {"000", "100", "010", "001", "110", "011", "101", "111"};
        std::string held;                                  // 병진 xyz · 회전 xyz
        if (cmo > 0) held = std::string(code[intOf(f, 1) & 7]) + code[intOf(f, 2) & 7];
        else { held = f.size() > 2 ? deckscan::trim(f[2]) : std::string(); held.insert(0, held.size() < 6 ? 6 - held.size() : 0, '0'); }
        bool same = true;                                  // 붙잡은 방향마다 나머지 두 축의 회전이 막혔으면 어느 점을 잡아도 같다
        for (size_t k = 0; k < 3; ++k) same = same && (held[k] == '0' || (held[3 + (k + 1) % 3] != '0' && held[3 + (k + 2) % 3] != '0'));
        setCell(b, rows[1], 0, cmo > 0 ? "1.0" : "-1.0");
        led.mark(bi, same ? Cls::Exact : Cls::Dropped, same ? "CMO " + real(cmo) + " 를 " + (cmo > 0 ? "1" : "-1") + " 로 적었다 — 회전이 막혀 있어 구속점이 무게중심이어도 같다"
                                                           : "CMO " + real(cmo) + " 의 구속점(XSPC · YSPC · ZSPC)을 옮기지 못해 무게중심에 걸었다 — 그 점을 도는 회전이 무게중심을 도는 회전이 된다");
        rewrites_.push_back("*MAT_RIGID " + std::to_string(intOf(cut(b, rows[0]), 0)) + " 의 CMO " + real(cmo) + " 를 무게중심 구속으로");
    } else if (kw == "*LOAD_SEGMENT") {
        for (size_t i = 0; i < rows.size(); ++i)
            if (intOf(cut(b, rows[i]), 7) != 0) {          // N5 — 여섯 · 여덟 절점 면은 둘째 카드가 딸린다(Vol_I 208520)
                cutLines(b, i + 1 < rows.size() ? std::vector<size_t>{rows[i], rows[i + 1]} : std::vector<size_t>{rows[i]});
                led.mark(bi, Cls::Dropped, "중간절점이 있는 면(N5 ~ N8)의 압력은 옮기지 않았다");
                ++i;
            }
        if (allCut(b)) leaveOut(b, "higher order segments");
    } else if (starts(kw, "*ELEMENT_MASS_PART")) {         // PID ADDMASS FINMASS LCID MWD(Vol_I 160131)
        for (const size_t r : rows) {
            const auto f = cut(b, r);
            if (realOf(f, 2) != 0) {
                cutLines(b, {r});
                led.mark(bi, Cls::Dropped, "마지막 질량(FINMASS)으로 적은 줄은 옮기지 않았다 — starter 는 그 값을 더하는 질량으로 읽는다(재 봄). ADDMASS 로 바꿔 적으면 옮겨진다");
            } else if (intOf(f, 3) || intOf(f, 4)) led.mark(bi, intOf(f, 3) ? Cls::Dropped : Cls::Approx, intOf(f, 3) ? "질량의 시간 곡선(LCID)은 읽히지 않는다" : "질량을 나누는 규칙(MWD)은 읽히지 않는다");
        }
        if (allCut(b)) leaveOut(b, "final masses are read as added masses");
    } else if (tieName(nameNow(b))) {
        tieCard(b, led);
    } else if (starts(kw, "*CONTACT_") && kw.find("TIE") == std::string::npos) {
        // 상대 쪽 두께(SBST)만 적으면 변환기가 두께를 켜지 않아 말없이 버려진다(convertcontacts.cxx:403). 기본값인 SFSAT 1.0 을 적으면 켜진다(재 봄)
        const auto c = contactOf(b, true);
        if (c.empty() || c[0].cardLine[2] < 0) return;
        const size_t at = B(b).begin + static_cast<size_t>(c[0].cardLine[2]);
        const auto f = cardcut::cut(lineNow(b, at), width(b)).f;
        if (realOf(f, 3) == 0 || realOf(f, 2) != 0 || realOf(f, 4) != 0) return;
        setCell(b, at, 4, "1.0");
        rewrites_.push_back(kw + " 의 SFSAT 를 기본값 1.0 으로(SBST 가 읽히게)");
    }
}

// ── 파트의 재질 · 섹션 ──────────────────────────────────────────────────────

namespace {
// 규칙이 받는다고 한 재질에서 starter 가 멈추는 쓰임(재질 × 요소 × 칸 — 잼 2026-12-23). use 는 그 재질을 쓰는 요소의 글자(S 솔리드 · 4 사면체 · T 두꺼운 셸 · s 셸 · c 적층 · b 보 · w 점용접 보 · B 네 절점 안전띠 · p 입자)이거나
// 카드의 칸(row · col — 0 부터)이 지켜야 할 것이다('+' 양수 · '0' 빈 칸이나 0 · '#' 표가 아닌 곡선). '!' 는 매뉴얼에 기본값이 없는 칸이 빈 것 — 덱이 채워야 하므로 카드를 남기고 말만 한다
// '-' 는 음수에 뜻이 없는 곡선 번호의 칸(매뉴얼 — 024 의 LCSR 처럼 뜻이 있거나 starter 가 지나치는 칸은 넣지 않는다. 음수를 하나씩 넣어 재 봄, 2026-12-26). why 는 칸의 이름이다
struct Stop { const char* name; const char* use; int row, col; const char* why; };
const Stop kStops[] = {
    {"*MAT_SEATBELT", "B", 0, 0, "네 절점으로 적은 안전띠는 starter 가 멈춘다(오류 21 · 197)"},
    {"*MAT_SEATBELT_2D", "B", 0, 0, "네 절점으로 적은 안전띠는 starter 가 멈춘다(오류 21 · 197)"},
    {"*MAT_SPOTWELD", "4", 0, 0, "사면체에 쓰면 starter 가 멈춘다(오류 226)"},
    {"*MAT_SPOTWELD", "b", 0, 0, "ELFORM 9 가 아닌 보에 쓰면 starter 가 멈춘다(오류 179 · 3047)"},
    {"*MAT_SPOTWELD_DAMAGE-FAILURE", "b", 0, 0, "ELFORM 9 가 아닌 보에 쓰면 starter 가 멈춘다(오류 179 · 3047)"},
    {"*MAT_SPOTWELD_DAMAGE-FAILURE", "4", 0, 0, "사면체에 쓰면 starter 가 멈춘다(오류 226)"},
    {"*MAT_ARUP_ADHESIVE", "4", 0, 0, "사면체에 쓰면 starter 가 멈춘다(오류 226)"},
    {"*MAT_ENHANCED_COMPOSITE_DAMAGE", "sT", 0, 0, "적층(*PART_COMPOSITE)이 아닌 셸과 두꺼운 셸에 쓰면 starter 가 멈춘다(오류 3047 · 526)"},
    {"*MAT_LAMINATED_COMPOSITE_FABRIC", "T", 0, 0, "두꺼운 셸에 쓰면 starter 가 멈춘다(오류 526)"},
    {"*MAT_LAMINATED_GLASS", "T", 0, 0, "두꺼운 셸에 쓰면 starter 가 멈춘다(오류 3046)"},
    {"*MAT_HYPERELASTIC_RUBBER", "sc", 0, 0, "셸에 쓰면 starter 가 멈춘다(오류 3046)"},
    {"*MAT_MOONEY-RIVLIN_RUBBER", "b", 0, 0, "보에 쓰면 starter 가 멈춘다(오류 3046)"},
    {"*MAT_PLASTICITY_COMPRESSION_TENSION", "b", 0, 0, "보에 쓰면 starter 가 멈춘다(오류 3046)"},
    {"*MAT_TRANSVERSELY_ANISOTROPIC_ELASTIC_PLASTIC", "T", 0, 0, "두꺼운 셸에 쓰면 starter 가 멈춘다(오류 3046)"},
    {"*MAT_TRANSVERSELY_ANISOTROPIC_ELASTIC_PLASTIC", "+", 0, 7, "곡선(HLCID)이 없으면 starter 가 멈춘다(오류 366)"},
    {"*MAT_HILL_3R", "T", 0, 0, "두꺼운 셸에 쓰면 starter 가 멈춘다(오류 3046)"},
    {"*MAT_HILL_3R", "+", 1, 3, "곡선(LCID)이 없으면 starter 가 멈춘다(오류 366)"},
    {"*MAT_TABULATED_JOHNSON_COOK", "+", 1, 2, "파손 곡선(LCF)이 없으면 starter 가 멈춘다(오류 3000)"},
    {"*MAT_TABULATED_JOHNSON_COOK_LOG_INTERPOLATION", "+", 1, 2, "파손 곡선(LCF)이 없으면 starter 가 멈춘다(오류 3000)"},
    {"*MAT_LOW_DENSITY_VISCOUS_FOAM", "0", 1, 4, "완화 곡선(LCID2)으로 준 점성은 starter 가 멈춘다(오류 2026 · 2000)"},
    {"*MAT_LOW_DENSITY_VISCOUS_FOAM", "+", 2, 0, "점성 항(Gi)이 없으면 starter 가 멈춘다"},
    {"*MAT_HILL_FOAM", "0", 0, 5, "시험 곡선(LCID)으로 준 상수는 starter 가 맞추지 못하고 멈춘다(오류 179 · 3046)"},
    {"*MAT_FU_CHANG_FOAM", "+", 0, 7, "표(TBID) 없이 상수로 적은 꼴은 starter 가 멈춘다(오류 866)"},
    {"*MAT_KELVIN-MAXWELL_VISCOELASTIC", "+", 0, 4, "긴 시간의 전단 계수(GI)가 0 이면 starter 가 멈춘다(오류 49)"},
    {"*MAT_SPRING_NONLINEAR_ELASTIC", "#", 0, 1, "힘 곡선(LCD)을 속도마다의 표로 주면 starter 가 멈춘다(오류 126)"},
    {"*MAT_SPRING_GENERAL_NONLINEAR", "#", 0, 1, "누름 곡선(LCDL)을 속도마다의 표로 주면 starter 가 멈춘다(오류 126)"},
    {"*MAT_SPRING_GENERAL_NONLINEAR", "#", 0, 2, "되돌림 곡선(LCDU)을 속도마다의 표로 주면 starter 가 멈춘다(오류 126)"},
    {"*MAT_KELVIN-MAXWELL_VISCOELASTIC", "!", 0, 2, "부피 탄성 계수(BULK)가 0 이라 starter 가 오류 49 로 멈춘다"},
    {"*MAT_KELVIN-MAXWELL_VISCOELASTIC", "!", 0, 3, "처음 전단 계수(G0)가 0 이라 starter 가 오류 49 로 멈춘다"},
    {"*MAT_ELASTIC", "!", 0, 2, "탄성 계수(E)가 0 이라 starter 가 오류 683 으로 멈춘다"},
    {"*MAT_PIECEWISE_LINEAR_PLASTICITY", "!", 0, 2, "탄성 계수(E)가 0 이다 — 응력 곡선(LCSS)이 없으면 starter 가 오류 276 으로 멈춘다"},
    {"*MAT_MODIFIED_PIECEWISE_LINEAR_PLASTICITY", "!", 0, 2, "탄성 계수(E)가 0 이다 — 응력 곡선(LCSS)이 없으면 starter 가 오류 276 으로 멈춘다"},
    {"*MAT_PLASTICITY_WITH_DAMAGE", "!", 0, 2, "탄성 계수(E)가 0 이다 — 응력 곡선(LCSS)이 없으면 starter 가 오류 276 으로 멈춘다"},
    {"*MAT_DAMAGE_2", "!", 0, 2, "탄성 계수(E)가 0 이다 — 응력 곡선(LCSS)이 없으면 starter 가 오류 276 으로 멈춘다"},
    {"*MAT_SIMPLIFIED_JOHNSON_COOK", "!", 0, 2, "탄성 계수(E)가 0 이라 starter 가 오류 276 으로 멈춘다"},
    {"*MAT_SIMPLIFIED_JOHNSON_COOK", "!", 1, 0, "항복 응력(A)이 0 이라 starter 가 오류 301 로 멈춘다"},
    {"*MAT_SIMPLIFIED_JOHNSON_COOK_ORTHOTROPIC_DAMAGE", "!", 0, 2, "탄성 계수(E)가 0 이라 starter 가 오류 276 으로 멈춘다"},
    {"*MAT_SIMPLIFIED_JOHNSON_COOK_ORTHOTROPIC_DAMAGE", "!", 1, 0, "항복 응력(A)이 0 이라 starter 가 오류 301 로 멈춘다"},
    {"*MAT_ISOTROPIC_ELASTIC_PLASTIC", "!", 0, 2, "전단 계수(G)가 0 이라 starter 가 오류 276 으로 멈춘다"},
    {"*MAT_ISOTROPIC_ELASTIC_PLASTIC", "!", 0, 3, "항복 응력(SIGY)이 0 이라 starter 가 오류 301 로 멈춘다"},
    {"*MAT_ISOTROPIC_ELASTIC_PLASTIC", "!", 0, 5, "부피 탄성 계수(BULK)가 0 이라 starter 가 오류 276 · 300 으로 멈춘다"},
    {"*MAT_BLATZ-KO_RUBBER", "!", 0, 2, "전단 계수(G)가 0 이라 starter 가 오류 828 로 멈춘다"},
    {"*MAT_FABRIC", "!", 0, 2, "탄성 계수(EA)가 0 이라 starter 가 오류 306 으로 멈춘다"},
    {"*MAT_ENHANCED_COMPOSITE_DAMAGE", "!", 0, 3, "가로 탄성 계수(EB)가 0 이다 — 푸아송비(PRBA)를 적었으면 starter 가 오류 307 로 멈춘다"},
    {"*MAT_LAMINATED_GLASS", "!", 0, 6, "유리의 파손 변형률(EFG)이 0 이라 starter 가 오류 208 · 209 로 멈춘다"},
    {"*MAT_LOW_DENSITY_FOAM", "!", 0, 3, "응력 곡선(LCID)이 없어 starter 가 오류 866 으로 멈춘다"},
    {"*MAT_LOW_DENSITY_VISCOUS_FOAM", "!", 0, 3, "응력 곡선(LCID)이 없어 starter 가 오류 126 으로 멈춘다"},
    {"*MAT_PLASTICITY_COMPRESSION_TENSION", "!", 1, 0, "압축 곡선(LCIDC)이 없어 starter 가 오류 126 으로 멈춘다"},
    {"*MAT_PLASTICITY_COMPRESSION_TENSION", "!", 1, 1, "인장 곡선(LCIDT)이 없어 starter 가 오류 126 으로 멈춘다"},
    {"*MAT_SAMP-1", "!", 1, 0, "인장 곡선(LCID-T)이 없어 starter 가 오류 126 으로 멈춘다"},
    {"*MAT_STRAIN_RATE_DEPENDENT_PLASTICITY", "!", 1, 0, "항복 응력 곡선(LC1)이 없어 starter 가 오류 2060 으로 멈춘다"},
    {"*MAT_SHAPE_MEMORY", "!", 1, 1, "변태가 끝나는 응력(SIG_ASF)이 0 이라 starter 가 오류 1122 로 멈춘다"},
    {"*MAT_SHAPE_MEMORY", "!", 1, 2, "되돌림이 시작되는 응력(SIG_SAS)이 0 이라 starter 가 오류 1123 으로 멈춘다"},
    {"*MAT_SOIL_AND_FOAM", "!", 0, 3, "제하의 부피 탄성 계수(KUN)가 0 이라 starter 가 오류 829 로 멈춘다"},
    {"*MAT_SPRING_ELASTOPLASTIC", "!", 0, 1, "강성(K)이 0 이라 starter 가 오류 156 으로 멈춘다"},
    {"*MAT_SPRING_ELASTOPLASTIC", "!", 0, 3, "항복 힘(FY)이 0 이라 starter 가 오류 156 으로 멈춘다"},
    {"*MAT_SPRING_GENERAL_NONLINEAR", "!", 0, 1, "누름 곡선(LCDL)이 없어 starter 가 오류 1057 로 멈춘다"},
    {"*MAT_SPRING_GENERAL_NONLINEAR", "!", 0, 2, "되돌림 곡선(LCDU)이 없어 starter 가 오류 1057 로 멈춘다"},
    {"*MAT_MOONEY-RIVLIN_RUBBER", "-", 1, 3, "LCID"},
    {"*MAT_SIMPLIFIED_RUBBER/FOAM", "-", 1, 3, "LC/TBID"},
    {"*MAT_SIMPLIFIED_RUBBER/FOAM", "-", 2, 0, "LCUNLD"},
    {"*MAT_SIMPLIFIED_RUBBER_WITH_DAMAGE", "-", 1, 3, "LC/TBID"},
    {"*MAT_SIMPLIFIED_RUBBER_WITH_DAMAGE", "-", 2, 0, "LCUNLD"},
    {"*MAT_CRUSHABLE_FOAM", "-", 0, 4, "LCID"},
    {"*MAT_PIECEWISE_LINEAR_PLASTICITY", "-", 1, 2, "LCSS"},
    {"*MAT_PIECEWISE_LINEAR_PLASTICITY_LOG_INTERPOLATION", "-", 1, 2, "LCSS"},
    {"*MAT_MODIFIED_PIECEWISE_LINEAR_PLASTICITY", "-", 1, 2, "LCSS"},
    {"*MAT_PLASTICITY_WITH_DAMAGE", "-", 1, 2, "LCSS"},
    {"*MAT_PLASTICITY_WITH_DAMAGE", "-", 1, 3, "LCSR"},
    {"*MAT_STRAIN_RATE_DEPENDENT_PLASTICITY", "-", 1, 2, "LC2"},
    {"*MAT_STRAIN_RATE_DEPENDENT_PLASTICITY", "-", 1, 3, "LC3"},
    {"*MAT_STRAIN_RATE_DEPENDENT_PLASTICITY", "-", 1, 4, "LC4"},
    {"*MAT_TABULATED_JOHNSON_COOK", "-", 1, 0, "LCK1"},
    {"*MAT_TABULATED_JOHNSON_COOK_LOG_INTERPOLATION", "-", 1, 0, "LCK1"},
    {"*MAT_SPRING_NONLINEAR_ELASTIC", "-", 0, 1, "LCD"},
    {"*MAT_SPRING_NONLINEAR_ELASTIC", "-", 0, 2, "LCR"},
    {"*MAT_DAMPER_NONLINEAR_VISCOUS", "-", 0, 1, "LCDR"},
};
}  // namespace

// 입자(SPH)에 쓸 수 있는 재질 — 하나씩 입자 파트에 넣어 starter 가 받는 것을 봤다(2026-12-24). 나머지는 멈춘다(3046 · 179 · 658)
const std::set<std::string> kParticle = {
    "*MAT_ELASTIC", "*MAT_VISCOELASTIC", "*MAT_GENERAL_VISCOELASTIC", "*MAT_ORTHOTROPIC_ELASTIC", "*MAT_MOONEY-RIVLIN_RUBBER", "*MAT_OGDEN_RUBBER", "*MAT_BLATZ-KO_RUBBER", "*MAT_SOFT_TISSUE", "*MAT_KELVIN-MAXWELL_VISCOELASTIC",
    "*MAT_CRUSHABLE_FOAM", "*MAT_SOIL_AND_FOAM", "*MAT_NULL", "*MAT_ELASTIC_FLUID", "*MAT_JOHNSON_COOK", "*MAT_SIMPLIFIED_JOHNSON_COOK", "*MAT_SIMPLIFIED_JOHNSON_COOK_ORTHOTROPIC_DAMAGE", "*MAT_TABULATED_JOHNSON_COOK",
    "*MAT_TABULATED_JOHNSON_COOK_LOG_INTERPOLATION", "*MAT_ISOTROPIC_ELASTIC_PLASTIC", "*MAT_STRAIN_RATE_DEPENDENT_PLASTICITY", "*MAT_PLASTICITY_COMPRESSION_TENSION", "*MAT_JOHNSON_HOLMQUIST_CONCRETE",
};

// 이 덱에서 이 재질을 그대로 두면 starter 가 멈추는 까닭 — 없으면 빈 글자
std::string OrWriter::stopsAt(int mid) const {
    const Material& k = *material(mid);
    if (usedBy(mid, "p") && !kParticle.count(k.name)) return "입자(SPH)에 쓰면 starter 가 멈춘다(오류 3046 · 179)";
    const size_t b = static_cast<size_t>(k.block);
    const auto rows = cardsOf(b);
    auto table = [&](int id) {
        for (size_t c = 0; c < out_.size(); ++c)
            if (const auto r = starts(B(c).keyword, "*DEFINE_TABLE") ? cardsOf(c) : std::vector<size_t>(); !r.empty() && idOf(cut(c, r[0]), 0) == id) return true;
        return false;
    };
    for (const Stop& s : kStops) {
        if (k.name != s.name) continue;
        const double v = static_cast<size_t>(s.row) < rows.size() ? realOf(cut(b, rows[static_cast<size_t>(s.row)]), static_cast<size_t>(s.col)) : 0;
        if (*s.use == '+' ? v <= 0 : *s.use == '0' ? v != 0 : *s.use == '#' ? v > 0 && table(static_cast<int>(v)) : usedBy(mid, s.use)) return s.why;
    }
    if (k.name != "*MAT_SOIL_AND_FOAM") return rubberStops(b);
    if (const int c = curveAt(rows.size() > 1 ? idOf(cut(b, rows[1]), 2) : 0); c >= 0) {
        const Curve v = curveOf(static_cast<size_t>(c));
        bool falls = !v.pt.empty();
        for (size_t i = 0; i < v.pt.size(); ++i) falls = falls && v.pt[i].first <= 0 && (!i || v.pt[i].first > v.pt[i - 1].first);
        if (falls) return std::string();
    }
    return "압력을 점(EPS · P)이나 부피 변형률이 양수인 곡선으로 주면 starter 가 멈춘다(오류 126 · 156)";
}

// 남긴 재질의 비면 안 되는 칸 — 매뉴얼에 기본값이 없어 채워 줄 수 없다. 어느 칸 때문에 starter 가 멈추는지 말한다(재질마다 칸을 하나씩 비워 재 봄, 2026-12-24)
void OrWriter::materialNeeds(size_t b, Ledger& led) {
    const std::string kw = bare(B(b).keyword);
    const auto rows = cardsOf(b);
    auto cells = [&](size_t r) { return r < rows.size() ? cut(b, rows[r]) : std::vector<std::string>(); };
    auto lacks = [&](size_t r, size_t c) { const auto f = cells(r); return !unread(f, c) && realOf(f, c) <= 0; };
    auto say = [&](const std::string& why) { led.mark(static_cast<int>(b), Cls::Dropped, kDeckFault + why + " — 덱의 값을 채워야 한다"); };
    const int mid = idOf(cells(0), 0);
    const bool massless = starts(kw, "*MAT_ADD_") || starts(kw, "*MAT_SPRING_") || starts(kw, "*MAT_DAMPER_") || kw == "*MAT_NULL" || kw == "*MAT_MUSCLE" || (starts(kw, "*MAT_SPOTWELD") && usedBy(mid, "w"));
    const bool spring = endsWith(kw, "_DISCRETE_BEAM") && kw != "*MAT_CABLE_DISCRETE_BEAM" && kw != "*MAT_ELASTIC_SPRING_DISCRETE_BEAM";      // LAW108 이 되는 것 — 둘은 LAW113 이다
    if (!massless && lacks(0, 1)) say(std::string(starts(kw, "*MAT_SEATBELT") ? "단위 길이의 질량(MPUL)" : "밀도(RO)") + "이 0 이라 starter 가 오류 " + (spring ? "1871 로 멈춘다" : "683 으로 멈춘다"));
    for (const Stop& s : kStops) {
        const size_t r = static_cast<size_t>(s.row), c = static_cast<size_t>(s.col);
        if ((*s.use != '!' && *s.use != '-') || kw != s.name || !lacks(r, c)) continue;
        const std::string why = s.why;
        const auto f = cells(r);
        if (*s.use == '-') {
            if (realOf(f, c) < 0) led.mark(static_cast<int>(b), Cls::Dropped, kDeckFault + why + " 에 음수(" + deckscan::trim(f[c]) + ")를 적었다 — 매뉴얼에 없는 꼴이고, starter 가 그 곡선을 읽지 못하고 멈춘다(오류 109999 · 200042)");
            continue;
        }
        const size_t open = why.find('(');             // 까닭의 첫 괄호가 칸의 이름이다
        if (realOf(f, c) < 0) led.mark(static_cast<int>(b), Cls::Dropped, why.substr(open + 1, why.find(')') - open - 1) + " 에 음수(" + deckscan::trim(f[c]) + ")를 적었다 — 곡선 번호로 준 값이면 starter 가 그 곡선을 읽지 못하고 멈춘다");
        else say(why);
    }
    if (kw == "*MAT_JOHNSON_COOK") {
        if (!lacks(1, 3) && lacks(1, 7)) say("변형률 속도의 기준(EPS0)이 0 이라 starter 가 오류 298 로 멈춘다(C 가 0 이면 쓰이지 않는다)");
        const bool eos = std::any_of(m_.parts.begin(), m_.parts.end(), [&](const auto& p) { return p.second.mid == mid && p.second.eosid; });
        if (eos && !lacks(1, 4) && lacks(2, 0)) say("비열(CP)이 0 이라 starter 가 오류 594 로 멈춘다(상태식과 열 무름을 함께 쓰는 재질)");
    } else if (starts(kw, "*MAT_SPOTWELD") && usedBy(mid, "w") && lacks(0, 2)) {
        say("탄성 계수(E)가 0 이라 starter 가 오류 156 으로 멈춘다");
    } else if ((kw == "*MAT_OGDEN_RUBBER" && lacks(0, 3)) || kw == "*MAT_HILL_FOAM") {      // PR 이 음수인 077 은 둘째 줄이 하나 더 있다. 시험 곡선으로 준 177 은 stopsAt 이 뺀다
        const bool ogden = kw == "*MAT_OGDEN_RUBBER";
        const size_t at = ogden && realOf(cells(0), 2) < 0 ? 2 : 1;
        const auto mu = cells(at), alpha = cells(at + 1);
        double sum = 0;
        bool open = false, any = false, pair = false;
        for (size_t c = 0; c < 8; ++c) {
            sum += realOf(mu, c) * realOf(alpha, c);
            open = open || unread(mu, c) || unread(alpha, c);
            any = any || realOf(mu, c) != 0;
            pair = pair || (realOf(mu, c) != 0 && realOf(alpha, c) != 0);
        }
        if (open || sum > 0) {}
        else if (ogden) say("상수의 곱의 합(MU · ALPHA)이 0 이하라 starter 가 오류 828 로 멈춘다");
        else if (!any) say("상수(C1 ~ C8)가 모두 0 이라 starter 가 오류 559 로 멈춘다");
        else if (!pair) say("상수가 있는 항의 지수(B)가 0 이라 starter 가 죽는다");
        else say("상수의 곱의 합(C · B)이 0 이하라 starter 가 오류 846 으로 멈춘다");
    } else if (kw == "*MAT_MOONEY-RIVLIN_RUBBER" && intOf(cells(1), 3) == 0 && !unread(cells(1), 3) && !unread(cells(0), 3) && !unread(cells(0), 4) && realOf(cells(0), 3) + realOf(cells(0), 4) <= 0) {
        say("상수의 합(A + B)이 0 이하라 starter 가 오류 828 로 멈춘다");
    } else if (kw == "*MAT_HYPERELASTIC_RUBBER" && lacks(0, 3)) {
        const auto c = cells(realOf(cells(0), 2) < 0 ? 2 : 1);
        if (!unread(c, 0) && !unread(c, 1) && realOf(c, 0) + realOf(c, 1) <= 0) say("상수의 합(C10 + C01)이 0 이하라 강성이 수가 아닌 값이 된다(starter 는 오류 없이 지나간다)");
    } else if (kw == "*MAT_LOW_DENSITY_VISCOUS_FOAM") {
        for (size_t r = 2; r < rows.size(); ++r) if (realOf(cells(r), 0) != 0 && lacks(r, 1)) { say("점성 항의 감쇠 상수(BETAi)가 0 이라 starter 가 오류 2026 으로 멈춘다"); break; }
    }
}

// 빈 칸은 LS-DYNA 에서 0(그 칸의 기본값)인데 starter 는 재질에 따라 정해지지 않은 값을 읽는다 — 138 의 T 를 비우면 돌릴 때마다 다르고, 177 의 항이 하나에서 셋이 되고, 077 의 C01 을 비우면
// 강성이 천 배가 된다. 그래서 남긴 재질의 빈 칸은 모두 0 으로 적고(탄성 · 강체는 칸을 하나씩 비워도 같아 그대로 둔다), 0 도 기본값으로 읽지 않는 칸에는 매뉴얼의 기본값을 적는다(재질마다 칸을 비운 것 · 0 · 기본값의 안쪽 값을 견줌, 2026-12-24)
void OrWriter::materialBlanks(Ledger& led) {
    static const struct { const char* name; size_t row, col; const char* value; const char* cell; } kDefaults[] = {
        {"*MAT_SIMPLIFIED_JOHNSON_COOK", 1, 7, "1.0", "EPSO"},
        {"*MAT_SIMPLIFIED_JOHNSON_COOK_ORTHOTROPIC_DAMAGE", 1, 7, "1.0", "EPSO"},
        {"*MAT_DAMAGE_2", 2, 0, "1.0e-10", "EPSD"},      // 0 이면 starter 가 손상을 통째로 만들지 않는다(convertmats.cxx:10753)
        {"*MAT_DAMAGE_2", 2, 1, "", "S"},                // 항복 응력 / 200 — 아래에서 셈한다
        {"*MAT_DAMAGE_2", 2, 2, "0.5", "DC"},
        {"*MAT_SPRING_MUSCLE", 0, 1, "1.0", "L0"},
        {"*MAT_TABULATED_JOHNSON_COOK", 0, 6, "1.0", "BETA"},      // 소성 일이 열이 되는 몫
        {"*MAT_TABULATED_JOHNSON_COOK_LOG_INTERPOLATION", 0, 6, "1.0", "BETA"},
    };
    size_t filled = 0;
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep || !starts(B(b).keyword, "*MAT_") || starts(B(b).keyword, "*MAT_ADD_") || B(b).begin == B(b).end) continue;
        const std::string kw = bare(nameNow(b));
        if (kw == "*MAT_ELASTIC" || kw == "*MAT_RIGID") continue;
        std::vector<std::string>& t = textOf(b);
        std::vector<size_t> rows;                      // 자료 줄 — 제목은 뺀다
        for (size_t i = 1; i < t.size(); ++i) if (!cardcut::isCommentLine(t[i])) rows.push_back(i);
        if (endsWith(B(b).keyword, "_TITLE") && !rows.empty()) rows.erase(rows.begin());
        auto placed = [&](size_t r) { return cards::commaCard(t[rows[r]]) || cardcut::cut(t[rows[r]], width(b)).fixed; };      // 칸이 어긋난 줄은 빈 칸이 어디인지 알 수 없다
        std::map<std::pair<size_t, size_t>, std::string> give;
        std::string said;
        for (const auto& d : kDefaults) {
            if (kw != d.name || d.row >= rows.size() || !placed(d.row)) continue;
            const auto f = cardcut::cut(t[rows[d.row]], width(b)).f;
            if (unread(f, d.col) || realOf(f, d.col) != 0) continue;
            std::string v = d.value;
            if (v.empty()) {                           // 105 의 S — 응력을 곡선(LCSS)이나 점(EPS · ES)으로 준 덱은 SIGY 가 쓰이지 않는다
                const double yield = realOf(cardcut::cut(t[rows[0]], width(b)).f, 4);
                bool points = false;
                if (rows.size() > 4) for (const std::string& x : cardcut::cut(t[rows[4]], width(b)).f) points = points || (!deckscan::trim(x).empty() && realOf({x}, 0) != 0);
                if (yield <= 0 || points || intOf(cardcut::cut(t[rows[1]], width(b)).f, 2)) { led.mark(static_cast<int>(b), Cls::Dropped, "손상 상수(S)가 비어 있다 — LS-DYNA 는 처음 항복 응력의 1/200 을 쓰는데 starter 는 손상이 없는 것으로 읽는다. S 를 적어야 한다"); continue; }
                v = deckscan::trim(newnoderefs::realField(yield / 200, width(b)));
            }
            give[{d.row, d.col}] = v;
            said += (said.empty() ? "" : " · ") + std::string(d.cell) + " " + v;
        }
        if (!said.empty()) led.mark(static_cast<int>(b), Cls::Exact, "0 이거나 빈 칸에 LS-DYNA 가 그때 쓰는 값을 적었다(" + said + ") — starter 는 0 을 그 값으로 읽지 않는다");
        while (!rows.empty() && cardcut::isBlank(t[rows.back()]) && (give.empty() || give.rbegin()->first.first < rows.size() - 1)) rows.pop_back();      // 끝의 빈 줄은 emit 이 뗀다
        bool any = false;
        for (size_t r = 0; r < rows.size(); ++r) {
            if (!placed(r)) continue;
            std::string now = t[rows[r]];
            auto f = cardcut::cut(now, width(b)).f;
            f.resize(std::max<size_t>(f.size(), 8));
            const bool comma = cards::commaCard(now);
            bool blank = false;
            for (size_t c = 0; c < 8; ++c) {
                const auto d = give.find({r, c});
                if (d == give.end() && !deckscan::trim(f[c]).empty()) continue;
                f[c] = d == give.end() ? "0" : d->second;
                blank = true;
                if (!comma) now = kw_setField(now, static_cast<int>(c) * width(b), width(b), f[c]);
            }
            if (!blank) continue;
            if (comma) {
                now.clear();
                for (const auto& x : f) now += (now.empty() ? "" : ",") + deckscan::trim(x);
            }
            t[rows[r]] = now;
            any = true;
        }
        filled += any;
    }
    if (filled) rewrites_.push_back("재질 카드 " + std::to_string(filled) + " 장의 빈 칸을 0 으로(그대로면 정해지지 않은 값으로 읽는 재질이 있다)");
}

// 점용접 보를 옮긴 덱에는 *CONTROL_UNITS 가 있어야 한다(오류 200040) — starter 가 카드 없이 쓰는 단위 이름을 적는다(적어도 모델의 값은 같다 — 재 봄)
void OrWriter::weldUnits(Ledger& led) {
    for (size_t b = 0; b < out_.size(); ++b) if (out_[b].keep && B(b).keyword == "*CONTROL_UNITS") return;
    for (const auto& [mid, k] : m_.materials) {
        const size_t b = static_cast<size_t>(k.block);
        if (!starts(k.name, "*MAT_SPOTWELD") || elastic(mid) || !out_[b].keep || !usedBy(mid, "w")) continue;
        addCards({"$ the starter wants unit names in a deck with spot weld beams - these are its defaults, no value changes", "*CONTROL_UNITS", "m         sec       kg        k"});
        led.mark(static_cast<int>(b), Cls::Approx, "점용접 보를 읽으려면 starter 가 *CONTROL_UNITS 를 찾는다 — 카드 없이 쓰는 단위 이름(m · sec · kg)을 적었다. 값은 덱의 단위 그대로다");
        rewrites_.push_back("*CONTROL_UNITS 를 더함");
        return;
    }
}

// 받지 않는 재질 — 같은 번호 · 제목의 탄성 재질을 넣는다. 대장의 분류는 규칙대로 못 옮김이다
void OrWriter::substitute(size_t b, const Material& k, Ledger& led) {
    const int w = width(b);
    auto num = [&](double v) { return newnoderefs::realField(v, w); };
    std::vector<std::string> v = {"*MAT_ELASTIC"};
    if (endsWith(B(b).keyword, "_TITLE")) { v[0] += "_TITLE"; v.push_back(L()[dataOf(b)[0]]); }
    const std::string id = std::to_string(k.id);
    v.push_back(std::string(static_cast<size_t>(w) - std::min(id.size(), static_cast<size_t>(w)), ' ') + id + num(k.ro) + num(k.e) + num(k.pr));
    out_[b].keep = true;
    rewrite(b, v);
    led.mark(static_cast<int>(b), Cls::Dropped, elasticNote(k));
    rewrites_.push_back(k.name + " " + id + " 을 *MAT_ELASTIC 으로");
}

// 받지 않는 솔리드 섹션(PERI · EFG · SPG …) — 같은 번호의 여느 솔리드로
void OrWriter::solidSection(size_t b, Ledger& led) {
    std::vector<std::string> v = {"*SECTION_SOLID"};
    if (endsWith(B(b).keyword, "_TITLE")) { v[0] += "_TITLE"; v.push_back(L()[dataOf(b)[0]]); }
    std::string ids;
    for (const auto& [sid, s] : m_.sections)
        if (s.block == static_cast<int>(b)) {
            const std::string id = std::to_string(sid);
            v.push_back(std::string(static_cast<size_t>(width(b)) - id.size(), ' ') + id + std::string(static_cast<size_t>(width(b)) - 1, ' ') + "1");
            ids += (ids.empty() ? "" : " · ") + id;
        }
    if (ids.empty()) return;
    out_[b].keep = true;
    rewrite(b, v);
    led.mark(static_cast<int>(b), Cls::Dropped, "대신 여느 솔리드 섹션(ELFORM 1)을 넣었다");
    rewrites_.push_back(B(b).keyword + " " + ids + " 을 *SECTION_SOLID ELFORM 1 로");
}

// 흐르는 파트 — 요소 줄을 빼고, 남은 요소가 하나도 받지 않는 접촉을 뺀다(빈 파트 세트의 접촉은 starter 가 죽는다 — 잼). *PART 줄은 checkParts 가 뺀다
void OrWriter::leaveOutFlow(Ledger& led) {
    if (flow_.empty()) return;
    std::map<int, std::map<int, size_t>> n;            // 블록 → 파트 → 뺀 요소
    std::unordered_set<int> live;                      // 남은 요소가 쓰는 절점
    for (size_t i = 0; i < m_.elems.size(); ++i) {
        const Elem& e = m_.elems[i];
        if (!flow_.count(e.pid)) { live.insert(m_.nodesOf(e), m_.nodesOf(e) + e.n); continue; }
        ++n[e.block][e.pid];
        Out& o = out_[static_cast<size_t>(e.block)];
        const CardAt& c = m_.cards[i];
        const size_t begin = B(static_cast<size_t>(e.block)).begin, end = B(static_cast<size_t>(e.block)).end;
        if (c.line < 0 || o.whole) continue;
        if (o.cut.empty()) o.cut.assign(end - begin, 0);
        size_t left = c.lines;
        for (size_t j = static_cast<size_t>(c.line); j < end && left; ++j)
            if (!cardcut::isCommentLine(L()[j])) { o.cut[j - begin] = 1; --left; }
    }
    for (const auto& [b, parts] : n) {
        size_t sum = 0;
        std::string ids;
        for (const auto& [pid, k] : parts) { sum += k; ids += (ids.empty() ? "" : " · ") + std::to_string(pid); }
        led.leave(b, Cls::Dropped, "흐르는 파트 " + ids + " 의 요소 " + std::to_string(sum) + " 개를 파트째 뺐다", sum);
        if (sum + lostIn(static_cast<size_t>(b)) < B(static_cast<size_t>(b)).items) continue;
        out_[static_cast<size_t>(b)].keep = false;
        out_[static_cast<size_t>(b)].note = "$ [export_solver] left out: " + B(static_cast<size_t>(b)).keyword + " (" + std::to_string(B(static_cast<size_t>(b)).line) + ") - parts the material flows through";
    }
    auto setOf = [&](Set::Kind k, int id) -> const Set* {
        const auto s = std::find_if(m_.sets.begin(), m_.sets.end(), [&](const Set& x) { return x.kind == k && x.id == id && x.resolved; });
        return s == m_.sets.end() ? nullptr : &*s;
    };
    // 접촉의 한 쪽(Vol_I *CONTACT SURFATYP — 0 세그먼트 세트 · 2 파트 세트 · 3 파트 · 4 절점 세트)이 뺀 파트뿐인가
    auto left = [&](int type, int id) {
        if (type == 3) return flow_.count(id) != 0;
        const Set* s = type == 2 ? setOf(Set::Kind::Part, id) : type == 0 && id ? setOf(Set::Kind::Segment, id) : type == 4 ? setOf(Set::Kind::Node, id) : nullptr;
        if (!s) return false;
        if (type == 2) return !s->ids.empty() && std::all_of(s->ids.begin(), s->ids.end(), [&](int p) { return flow_.count(p) || !m_.parts.count(p); });
        if (type == 4) return !s->ids.empty() && std::none_of(s->ids.begin(), s->ids.end(), [&](int v) { return live.count(v) != 0; });
        return !s->segments.empty() && std::none_of(s->segments.begin(), s->segments.end(), [&](const std::array<int, 4>& g) { return std::all_of(g.begin(), g.end(), [&](int v) { return live.count(v) != 0; }); });
    };
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep || !starts(B(b).keyword, "*CONTACT_")) continue;
        const auto c = contactOf(b, false);
        if (c.empty() || (!left(c[0].sstyp, c[0].ssid) && !left(c[0].mstyp, c[0].msid))) continue;
        out_[b].keep = false;
        out_[b].note = "$ [export_solver] left out: " + B(b).keyword + " (" + std::to_string(B(b).line) + ") - one side is only parts that were left out";
        led.mark(static_cast<int>(b), Cls::Dropped, "한 쪽이 뺀 파트(흐르는 것)뿐이라 접촉을 뺐다");
    }
}

// 재질 · 섹션이 파일에 없는 파트 — 요소가 없으면 뺀다. 요소가 있는데 받지 않는 섹션이면 까닭을 돌려준다. 덱에 카드가 아예 없는 파트는 적어 두기만 한다
std::string OrWriter::checkParts(Ledger& led) {
    std::map<int, std::map<int, size_t>> used;      // 파트 → 그 요소가 적힌 블록 → 요소 수
    for (const Elem& e : m_.elems) if (e.family != Family::Mass && e.family != Family::Plotel) ++used[e.pid][e.block];
    std::string bad;
    size_t n = 0;
    auto refuse = [&](int pid, const std::string& what) {
        if (++n <= 10) bad += (bad.empty() ? "" : ", ") + std::string("파트 ") + std::to_string(pid) + "(" + what + ")";
    };
    auto kept = [&](int mid, int secid) {   // 재질 · 섹션 카드가 낸 파일에 있나
        const Material* mat = material(mid);
        const auto sec = m_.sections.find(secid);
        return std::make_pair(mat && out_[static_cast<size_t>(mat->block)].keep, sec != m_.sections.end() && sec->second.block >= 0 && out_[static_cast<size_t>(sec->second.block)].keep);
    };
    for (size_t b = 0; b < out_.size(); ++b)
        if (!undefined_.count(b))
            for (const Card& c : partCards(b)) if (unread(cut(b, c.line), 0)) { open_.insert('P'); open_.insert('R'); }      // 번호를 풀지 못한 변수로 적은 파트
    // 정의 없는 변수를 써서 뺀 파트 · 섹션 · 재질 카드가 요소의 것이면 그 요소가 서지 않는다
    std::string empty;
    size_t bare = 0;
    auto stripped = [&](int pid, int block) {
        const auto u = undefined_.find(static_cast<size_t>(std::max(block, 0)));
        if (block < 0 || u == undefined_.end() || out_[u->first].keep) return false;
        if (++bare <= 10) empty += (empty.empty() ? "" : ", ") + std::string("파트 ") + std::to_string(pid) + "(" + B(u->first).keyword + " 의 " + joined(u->second) + ")";
        return true;
    };
    int unnamed = -1;                       // 번호가 그런 변수인 *PART
    for (const auto& [b, names] : undefined_)
        if (const auto d = starts(B(b).keyword, "*PART_COMPOSITE") ? dataOf(b) : std::vector<size_t>(); d.size() > 1 && unread(cut(b, d[1]), 0)) unnamed = static_cast<int>(b);
        else for (const Card& c : partCards(b)) if (unread(cut(b, c.line), 0)) unnamed = static_cast<int>(b);
    std::set<int> noEos;                    // EOSID 를 0 으로 적을 파트
    for (const auto& [pid, p] : m_.parts) {
        const bool has = used.count(pid) != 0;
        if (p.block < 0 && open_.count('P')) {
            for (const auto& [eb, k] : used[pid]) led.mark(eb, Cls::Approx, "이 요소의 *PART 카드가 있는지 확인하지 못했다 — 번호를 풀지 못한 변수로 적은 *PART 가 있다");
            continue;
        }
        if (p.block < 0 && stripped(pid, unnamed)) continue;
        if (p.block < 0) {                  // *PART 카드가 없는 요소
            for (const auto& [eb, k] : used[pid])
                led.mark(eb, Cls::Dropped, (meshDeck(m_) ? "" : kDeckFault) + std::string("*PART 카드가 덱에 없는 요소 ") + std::to_string(k) + " 개(PID " + std::to_string(pid) + ") — starter 가 읽지 못한다(오류 402)");
            noMaterial_.push_back(pid);
            noSection_.push_back(pid);
            continue;
        }
        if (has && !flow_.count(pid) && stripped(pid, p.block)) continue;
        if (!out_[static_cast<size_t>(p.block)].keep) {      // 그 카드를 빼면 요소가 파트를 잃는다(오류 402)
            if (has && !flow_.count(pid)) refuse(pid, B(static_cast<size_t>(p.block)).keyword);
            continue;
        }
        if (flow_.count(pid)) { gone_.insert(pid); continue; }
        if (p.composite) {
            if (!has) continue;
            for (const Ply& y : p.plies) if (const Material* k = material(y.mid); k && stripped(pid, k->block)) break;
            for (const int mid : plies_[p.block])
                if (!material(mid)) {
                    noMaterial_.push_back(pid);
                    led.mark(p.block, Cls::Dropped, "층의 재질 " + std::to_string(mid) + " 카드가 덱에 없다 — starter 가 읽지 못한다(오류 31 · 179)");
                }
            continue;
        }
        if (!p.mid || !p.secid) {           // 재질 · 섹션 번호를 &변수로 적은 카드는 번호를 모른다 — 판정하지 않는다
            const auto d = dataOf(static_cast<size_t>(p.block));
            if (std::any_of(d.begin(), d.end(), [&](size_t j) { return L()[j].find('&') != std::string::npos; })) continue;
        }
        const Material* mat = material(p.mid);
        const auto sec = m_.sections.find(p.secid);
        const size_t sb = sec == m_.sections.end() || sec->second.block < 0 ? out_.size() : static_cast<size_t>(sec->second.block);
        const auto [matOk, secOk] = kept(p.mid, p.secid);
        if (!matOk || !secOk) {
            if (!has) { gone_.insert(pid); continue; }
            if ((!secOk && sb < out_.size() && stripped(pid, static_cast<int>(sb))) || (!matOk && mat && stripped(pid, mat->block))) continue;
            if (sb < out_.size() && !secOk) refuse(pid, B(sb).keyword);
            if (!mat) noMaterial_.push_back(pid);
            if (sb == out_.size()) noSection_.push_back(pid);
            if (!mat || sb == out_.size())
                led.mark(p.block, Cls::Dropped, "파트 " + std::to_string(pid) + " 의 " + (!mat ? std::string("재질") : std::string("섹션")) + " 카드가 덱에 없다 — starter 가 읽지 못한다(오류 178 · 179)");
        }
        if (p.eosid && matOk) {
            if ((secOk && sec->second.keyword == "*SECTION_SHELL") || (mat->name != "*MAT_NULL" && mat->name != "*MAT_JOHNSON_COOK")) noEos.insert(pid);
        }
    }
    if (n) return "starter 가 받지 못하는 섹션을 쓰는 파트가 있다 — " + bad + (n > 10 ? " 외 " + std::to_string(n - 10) + " 파트" : "") +
                  ". 그 카드를 빼면 파트가 비어 starter 가 파일을 읽지 못한다";
    if (bare) return "정의가 덱과 끌어온 파일에 없거나 읽히지 않는 꼴로 적은 변수를 쓰는 카드를 빼면 서지 않는 파트가 있다 — " + empty + (bare > 10 ? " 외 " + std::to_string(bare - 10) + " 파트" : "") +
                     ". starter 는 파트 · 섹션 · 재질 카드가 없는 요소에서 멈춘다. 변수를 정의하거나 값을 적는다";
    if (gone_.empty() && noEos.empty()) return std::string();
    for (size_t b = 0; b < out_.size(); ++b) {
        if (!out_[b].keep) continue;
        for (const Card& c : partCards(b)) {
            const int pid = idOf(cut(b, c.line), 0);
            if (isCut(b, c.line)) continue;            // 두 번 적은 파트의 뒤엣것
            if (gone_.count(pid)) {
                cutLines(b, c.all);
                led.leave(static_cast<int>(b), Cls::Dropped, flow_.count(pid) ? "재질이 메시를 지나 흐르는 파트(ALE · 오일러) " + std::to_string(pid) + " 를 요소째 뺐다 — starter 는 재질 없는 파트에서 멈춘다"
                                                                             : "요소가 없고 재질이나 섹션도 옮겨지지 않은 파트 " + std::to_string(pid) + " 를 뺐다");
            } else if (noEos.count(pid)) {
                setCell(b, c.line, 3, "0");
                led.mark(static_cast<int>(b), Cls::Exact, "파트 " + std::to_string(pid) + " 의 EOSID 를 0 으로 적었다 — 이 재질 · 요소는 상태식을 쓰지 않는다");
            }
        }
        if (allCut(b)) leaveOut(b, "no part in it could be used");
    }
    return std::string();
}

// *LOAD_SHELL_SET · _ELEMENT → 셸의 절점 차례로 지은 세그먼트의 압력. 부호 규칙은 둘 다 「양의 압력은 -t 방향」 이다(Vol_I 210551-210552)
void OrWriter::shellPressure(Ledger& led) {
    std::unordered_map<int, uint32_t> shells;
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string kw = bare(B(b).keyword);
        const bool one = kw == "*LOAD_SHELL_ELEMENT";
        if (!out_[b].keep || (kw != "*LOAD_SHELL_SET" && !one)) continue;
        if (shells.empty())
            for (uint32_t i = 0; i < m_.elems.size(); ++i) if (m_.elems[i].family == Family::Shell) shells.emplace(m_.elems[i].id, i);
        auto ring = [&](int eid) {                         // 셸의 네 칸(삼각은 넷째 = 셋째) — 없으면 빈 목록
            std::vector<int> n;
            const auto it = shells.find(eid);
            if (it == shells.end()) return n;
            const Elem& e = m_.elems[it->second];
            const int* q = m_.nodesOf(e);
            const int c = shapeCorners(e.shape);
            if (c >= 3) n = {q[0], q[1], q[2], q[c == 4 ? 3 : 2]};
            return n;
        };
        std::vector<std::string> v = {one ? "*LOAD_SEGMENT" : "*LOAD_SEGMENT_SET"};
        size_t lost = 0;
        for (const size_t r : cardsOf(b)) {
            if (isCut(b, r)) continue;
            const auto f = cardcut::cut(lineNow(b, r), width(b)).f;
            const int id = idOf(f, 0);
            if (one) {                                     // EID LCID SF AT → LCID SF AT N1 N2 N3 N4
                const auto n = ring(id);
                if (n.empty()) { ++lost; continue; }
                std::vector<std::string> g;
                for (size_t k = 1; k < 4; ++k) g.push_back(k < f.size() ? deckscan::trim(f[k]) : std::string());
                for (const int x : n) g.push_back(std::to_string(x));
                v.push_back(rowOf(g, width(b)));
                continue;
            }
            const Set* s = modelSet(Set::Kind::Shell, id);
            const int sid = fresh(setIds_);
            std::vector<std::string> seg = {"*SET_SEGMENT", i10(sid)};
            for (const int e : s ? s->ids : std::vector<int>())
                if (const auto n = ring(e); !n.empty()) seg.push_back(i10(n[0]) + i10(n[1]) + i10(n[2]) + i10(n[3]));
            if (seg.size() == 2) { ++lost; continue; }
            addCards(seg);
            v.push_back(kw_setField(lineNow(b, r), 0, width(b), std::to_string(sid)));
        }
        const std::string what = one ? "셸 요소" : "셸 세트";
        if (lost) led.mark(static_cast<int>(b), Cls::Dropped, what + " " + std::to_string(lost) + " 개를 풀지 못해 옮기지 못했다 — starter 는 이 카드에서 멈춘다(오류 3066)");
        if (v.size() == 1) { if (out_[b].keep) leaveOut(b, "its shells are not in the mesh"); continue; }
        rewrite(b, v);
        led.mark(static_cast<int>(b), Cls::Exact, what + (one ? "의 절점으로 *LOAD_SEGMENT 를 적었다" : "를 세그먼트 세트로 옮겨 *LOAD_SEGMENT_SET 으로 적었다"));
        rewrites_.push_back(kw + " 을 " + v[0] + " 으로");
    }
}

std::string OrWriter::plan(Ledger& led) {
    undefinedCards(led);
    plainCards(led);
    for (size_t b = 0; b < out_.size(); ++b)          // 멤버를 풀지 못한 세트의 번호까지
        if (starts(B(b).keyword, "*SET_")) if (const auto r = cardsOf(b); !r.empty()) setIds_.insert(idOf(cut(b, r[0]), 0));
    for (size_t b = 0; b < out_.size(); ++b) {
        const bool stop = B(b).keyword == "*CONTROL_TERMINATION";
        if ((!stop && !starts(B(b).keyword, "*DEFINE_")) || (stop && undefined_.count(b))) continue;
        const auto r = cardsOf(b);
        if (r.empty()) continue;
        if (stop) { end_ = realOf(cut(b, r[0]), 0); stop_ = static_cast<int>(b); continue; }      // 둘이면 뒤의 것(Builder::readAnalysis 와 같다)
        curveIds_.insert(idOf(cut(b, r[0]), 0));
        if (const auto [k, cards] = definitions(b); k == 'c') for (const Card& c : cards) coords_.insert(intOf(cut(b, c.line), 0));
    }
    for (const auto& [mid, k] : m_.materials) matIds_.insert(mid);
    for (const auto& [sid, s] : m_.sections) sectionIds_.insert(sid);
    parameters(led);
    sets(led);
    modelOnly_ = modelOnly(openradiossTarget(), m_);
    std::set<std::pair<int, char>> seen;
    const Elem* last = nullptr;
    for (const Elem& e : m_.elems) {
        if (last && last->pid == e.pid && last->family == e.family && last->shape == e.shape) continue;      // 큰 메시에서 파트를 요소마다 다시 찾지 않는다
        last = &e;
        const auto p = m_.parts.find(e.pid);
        const auto sec = p == m_.parts.end() ? m_.sections.end() : m_.sections.find(p->second.secid);
        const char use = e.family == Family::Solid ? (shapeCorners(e.shape) == 4 ? '4' : 'S') : e.family == Family::TShell ? 'T' : e.family == Family::Shell ? 's' :
                         e.family == Family::Seatbelt && sec != m_.sections.end() && sec->second.keyword == "*SECTION_SHELL" ? 'B' : e.family != Family::Beam ? 'o' :
                         sec != m_.sections.end() && sec->second.elform == 9 ? 'w' : 'b';
        if (p != m_.parts.end() && seen.insert({e.pid, use}).second)
            for (const int mid : materialsOf(p->second)) uses_[mid] += use == 's' && p->second.composite ? 'c' : use;
    }
    for (size_t b = 0; b < out_.size(); ++b) {        // 입자는 가운데 모델에 없다 — 그 파트의 재질도 요소의 것처럼 정한다
        if (!starts(B(b).keyword, "*ELEMENT_SPH") || !stays(b, led) || undefined_.count(b)) continue;
        for (const size_t j : dataOf(b)) {
            const auto p = m_.parts.find(idOf(cut(b, j), 1));
            const auto sec = p == m_.parts.end() || p->second.block < 0 ? m_.sections.end() : m_.sections.find(p->second.secid);
            if (sec == m_.sections.end() || sec->second.keyword != "*SECTION_SPH" || undefined_.count(static_cast<size_t>(sec->second.block))) continue;
            if (sph_.insert(p->first).second) uses_[p->second.mid] += 'p';
        }
    }
    const auto received = [&](int mid) {
        const auto& e = led.entries()[static_cast<size_t>(material(mid)->block)];
        return e.rule && (e.rule->cls == Cls::Exact || e.rule->cls == Cls::Approx);
    };
    mat_ = planMaterials(m_, [&](int mid) {
        const size_t b = static_cast<size_t>(material(mid)->block);
        return !undefined_.count(b) && !curveless_.count(b) && received(mid) && stopsAt(mid).empty();
    }, true, [&](int mid) {
        const Material& k = *material(mid);
        if (k.noElastic.empty()) return std::string();
        const auto u = undefined_.find(static_cast<size_t>(k.block));
        const auto c = curveless_.find(static_cast<size_t>(k.block));
        const std::string why = u != undefined_.end() ? undefinedWhy(u->second) : c != curveless_.end() ? c->second : received(mid) ? stopsAt(mid) : std::string();
        return k.noElastic + (why.empty() ? "" : " · " + why);
    }, sph_);
    if (!mat_.refuse.empty()) return mat_.refuse;
    for (const auto& [pid, p] : m_.parts) if (p.kind == PartKind::Flow) flow_.insert(pid);
    if (sph_.empty() && std::all_of(m_.elems.begin(), m_.elems.end(), [&](const Elem& e) { return flow_.count(e.pid) != 0; }))
        return m_.elems.empty() ? "입자만 있는 덱인데 입자 섹션(*SECTION_SPH)을 쓰는 파트가 없다 — 옮길 수 있는 요소가 없다" : "재질이 메시를 지나 흐르는 파트(ALE · 오일러)뿐이다 — 빼면 남는 요소가 없다";
    std::map<size_t, const Material*> swap;            // 블록 → 탄성으로 대신할 재질
    for (const int mid : mat_.elastic) {
        const size_t b = static_cast<size_t>(material(mid)->block);
        swap.emplace(b, material(mid));
        if (undefined_.count(b) || curveless_.count(b)) out_[b].note.clear();      // 뺀 자리에 탄성을 적는다
        else if (received(mid)) led.drop(static_cast<int>(b), stopsAt(mid));
    }
    stiff_ = stiffMaterial();
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string kw = bare(B(b).keyword);
        if (kw != "*INITIAL_STRESS_SHELL" && kw != "*CONSTRAINED_INTERPOLATION") continue;
        const auto r = cardsOf(b);
        if (r.empty()) continue;
        const long long second = intOf(cut(b, r[0]), 1);      // NPLANE · DNID
        if (kw == "*CONSTRAINED_INTERPOLATION") follower_.insert(second);
        else if (second <= 1) onePoint_ = true;
    }

    size_t nodeLines = 0;
    for (size_t b = 0; b < out_.size(); ++b) if (B(b).keyword == "*NODE") nodeLines += B(b).items;
    if (nodeLines > m_.nodes.size())
        for (size_t b = 0; b < out_.size(); ++b)
            if (B(b).keyword == "*NODE")
                for (const size_t j : dataOf(b)) {
                    std::vector<std::string> f;
                    bool same = false;
                    if (const Node* n = nodeLine(L()[j], keywordFieldWidth(L()[B(b).begin], m_.deck.fieldWidth), f, same)) lastNode_[n->id] = j;
                }
    for (uint32_t i = 0; i < m_.elems.size(); ++i)
        if (const Shape sh = m_.elems[i].shape; sh == Shape::Tri6 || sh == Shape::Quad8 || sh == Shape::Hex20) quad_[m_.elems[i].block].push_back(i);
        else if (sh == Shape::Tri3 && m_.elems[i].family == Family::Shell && m_.cards[i].line >= 0) tri_.emplace(static_cast<size_t>(m_.cards[i].line), i);
        else if (m_.elems[i].family == Family::Beam && m_.cards[i].line >= 0) beam_.emplace(static_cast<size_t>(m_.cards[i].line), i);

    std::map<int, uint32_t> tail;                      // 블록 → 여러 줄 꼴의 마지막 요소
    for (uint32_t i = 0; i < m_.elems.size(); ++i) if (m_.cards[i].lines > 1 && m_.cards[i].line >= 0) tail[m_.elems[i].block] = i;
    for (const auto& [block, i] : tail) {
        const size_t b = static_cast<size_t>(block);
        size_t left = m_.cards[i].lines;
        for (size_t j = static_cast<size_t>(m_.cards[i].line); j < B(b).end && left; ++j) if (!cardcut::isCommentLine(L()[j])) { out_[b].tail = j - B(b).begin; --left; }
    }

    auto joinedLeft = [](size_t b, size_t n, Ledger& led) {
        led.mark(static_cast<int>(b), Cls::Approx, "유리에서 합친 절점을 가리키는 칸 " + std::to_string(n) + " 개를 고치지 못했다 — 그 절점을 요소에 붙지 않은 채 남겨 두었다. 이 카드를 확인한다");
    };
    std::vector<size_t> carried;                       // 옮긴 블록 — 몇 개를 옮겼는지는 뺄 것을 다 뺀 뒤에 센다
    for (size_t b = 0; b < out_.size(); ++b) {
        const std::string& kw = B(b).keyword;
        if (B(b).begin == B(b).end || kw == "*KEYWORD" || kw == "*END" || starts(kw, "*KEYWORD_")) continue;
        const auto& e = led.entries()[b];
        Out& o = out_[b];
        if (starts(kw, "*SET_") || !o.note.empty()) {  // sets · plainCards 가 정했다
            if (const auto left = m_.joinedLeft.find(static_cast<int>(b)); o.keep && left != m_.joinedLeft.end()) joinedLeft(b, left->second, led);
            continue;
        }
        o.keep = stays(b, led);
        if (modelOnly_ && (kw == "*CONTROL_TERMINATION" || kw == "*CONTROL_TIMESTEP")) o.keep = false;
        if (o.keep && kw == "*CONTROL_TERMINATION" && stop_ > static_cast<int>(b)) {      // starter 는 카드마다 /RUN 을 하나씩 쓴다(재 봄)
            leaveOut(b, "a later card sets the end time");
            led.leave(static_cast<int>(b), Cls::Approx, kLastWins);
            continue;
        }
        if (const auto k = swap.find(b); k != swap.end()) { substitute(b, *k->second, led); continue; }
        if (!o.keep && starts(kw, "*SECTION_SOLID_")) solidSection(b, led);
        if (!o.keep) {
            if (e.cls == Cls::Dropped) o.note = "$ [export_solver] left out: " + kw + " (" + std::to_string(B(b).line) + ")";
            if (starts(kw, "*DATABASE_")) led.unused(static_cast<int>(b), "출력 요청이다 — 뺐다(starter 가 멈추거나 쓰지 않는 요청이거나, 이 판이 남기지 않는 꼴이다)");
            continue;
        }
        if (o.whole) continue;                         // 섹션을 새로 적었다
        carried.push_back(b);
        if (leaveOutLost(b)) continue;
        if (const auto left = m_.joinedLeft.find(static_cast<int>(b)); left != m_.joinedLeft.end())
            joinedLeft(b, left->second, led);
        meshLines(b, led);
        quadratic(b, led);
        composite(b, led);
        partOptions(b, led);
        prony(b, led);
        if (!erosion(b, led)) continue;
        if (kw != "*TITLE" && !o.whole) freeBlanks(b);
        unbreakable(b, led);
        renameContact(b);
        softStiffness(b, led);
        lostFields(b, led);
        sectionNotes(b, led);
        layerAngles(b, led);
        otherNotes(b, led);
    }
    materialBlanks(led);
    laterCards(led);
    leaveOutFlow(led);
    const std::string refused = checkParts(led);
    particles(led);
    definedAxes(led);
    misread(led);
    refs(led);
    spinsTogether(led);
    frictions(led);
    histories(led);
    localAxes(led);
    nodeSpeeds(led);                                   // 상자가 절점 세트가 된 뒤
    inertias(led);
    timeCurves(led);
    shellPressure(led);
    rigidBodies();
    spotWelds(led);                                    // 용접도 강체로 등록한다 — 그 절점의 카드를 아래 둘이 가른다
    rigidSets(led);
    initialSpeeds(led);
    zeroSpeeds(led);
    wallNodes(led);
    tables(led);
    plainCurves(led);
    weldUnits(led);
    for (const size_t b : carried) {
        if (led.entries()[b].cls == Cls::Dropped && !out_[b].keep) continue;      // 통째로 뺐다
        led.wrote(static_cast<int>(b), std::max<size_t>(B(b).items, 1) - lostIn(b) - led.entries()[b].left);
    }
    return refused;
}

void OrWriter::emit(std::ostream& out, const std::vector<std::string>& head) {
    out << "*KEYWORD" << (m_.deck.fieldWidth >= 20 ? " LONG=Y" : m_.deck.fieldWidth == 10 ? " I10=Y" : "") << '\n';
    for (const auto& h : head) out << "$ " << h << '\n';
    if (!noMaterial_.empty() || !noSection_.empty() || m_.parts.empty())
        out << "$ NOTE: parts without a material or section card - the OpenRadioss starter stops on this file until they are filled in\n";
    for (size_t b = 0; b < out_.size(); ++b) {
        const Out& o = out_[b];
        if (!o.keep) { if (!o.note.empty()) out << o.note << '\n'; continue; }
        // 마지막 카드 뒤의 빈 줄은 뗀다 — starter 는 빈 줄을 0 인 카드로 읽는다. 요소의 옵션 카드는 비었어도 제 줄이 있어야 한다(없으면 오류 100102)
        const std::string* first = o.changed ? o.text.data() : L().data() + B(b).begin;
        const size_t n = o.changed ? o.text.size() : B(b).end - B(b).begin;
        size_t last = o.whole ? 0 : o.tail;
        for (size_t j = 0; j < n; ++j) if (!cardcut::isBlank(first[j]) && !cardcut::isCommentLine(first[j])) last = std::max(last, j);
        for (size_t j = 0; j < n; ++j) if ((j <= last || !cardcut::isBlank(first[j])) && (j >= o.cut.size() || !o.cut[j])) out << first[j] << '\n';
    }
    if (!added_.empty()) out << "$ [export_solver] added cards\n";
    for (const auto& l : added_) out << l << '\n';
    out << "*END\n";
}

std::string OrWriter::detailJson() const {
    size_t kept = 0;
    for (const Out& o : out_) kept += o.keep;
    auto ints = [](const std::vector<int>& v) {
        std::string s = "[";
        for (size_t i = 0; i < v.size(); ++i) s += (i ? ", " : "") + std::to_string(v[i]);
        return s + "]";
    };
    auto num = [](double v) { const std::string t = real(v); return t.back() == '.' ? t + "0" : t; };   // 「3.」 은 JSON 이 아니다
    std::string swapped;
    for (const int mid : mat_.elastic) {
        const Material& k = *material(mid);
        swapped += (swapped.empty() ? "" : ", ") + std::string("{\"mid\": ") + std::to_string(mid) + ", \"material\": " + json::quote(k.name) + ", \"density\": " + num(k.ro) + ", \"young\": " + num(k.e) + ", \"poisson\": " + num(k.pr) + "}";
    }
    std::string s = "{\"kept_blocks\": " + std::to_string(kept) + ", \"rewrites\": [";
    for (size_t i = 0; i < rewrites_.size() && i < 200; ++i) s += (i ? ", " : "") + json::quote(rewrites_[i]);
    return s + "], \"rewrite_count\": " + std::to_string(rewrites_.size()) + ", \"parts_without_material\": " + ints(noMaterial_) +
           ", \"parts_without_section\": " + ints(noSection_) + ", \"parts_left_out\": " + ints(std::vector<int>(flow_.begin(), flow_.end())) + ", \"elastic_substitutes\": [" + swapped + "]}";
}

}  // namespace rad

const Target& openradiossTarget() {
    using rad::kRules;
    static const Target t{"openradioss", "OpenRadioss", ".k", "OpenRadioss starter 0809b7b (2025-11-07)",
                          RuleTable{kRules, sizeof(kRules) / sizeof(kRules[0])},
                          [](const Model& m) -> std::unique_ptr<Writer> { return std::make_unique<rad::OrWriter>(m); }, true,
                          {Analysis::Static, Analysis::Dynamic, Analysis::Eigen, Analysis::Thermal, Analysis::Mixed}};
    return t;
}

}  // namespace solver_export
}  // namespace KooRemapper
