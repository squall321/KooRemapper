// 솔버 내보내기 — 덱의 곡선 · 표 · 재질 · 셸 단면 · 모래시계 카드 읽기와 재질 카드의 판정. 칸과 식은 LS-DYNA R16 설명서의 것이다(줄 번호는 Vol_I · Vol_II)
#include "export/ExportPhysics.h"

#include "export/ExportCards.h"          // Row
#include "export/ExportTarget.h"         // real
#include "parser/MaterialIds.h"          // 한 키워드 아래 쌓인 재질 묶음 셈의 정본
#include "util/StrictJson.h"

#include <algorithm>
#include <cmath>
#include <optional>

namespace KooRemapper {
namespace solver_export {

namespace {

bool starts(const std::string& s, const char* head) { return s.rfind(head, 0) == 0; }
std::string str(int v) { return std::to_string(v); }

struct Table { int block = -1; std::string bad; std::vector<std::pair<double, int>> rows; };   // (값, 곡선 블록)

struct Reader {
    const Model& m;
    Physics& ph;
    std::vector<cardcut::Block> blocks;      // Deck::blocks 와 같은 차례(펼쳐 없어진 *INCLUDE 만 그 뒤에 더 있다)
    std::map<int, Curve> curves;             // 블록 → 곡선
    std::map<int, int> curveAt;              // LCID → 블록
    std::map<int, Table> tables;             // TBID → 표

    int width(size_t b) const { return cardWidth(m, blocks[b].kwLine); }
    Row row(const std::vector<size_t>& lines, size_t k, int w, std::string* bad) const {
        return {k < lines.size() ? cardcut::cut(m.deck.lines[lines[k]], w).f : std::vector<std::string>(), bad};
    }

    void readCurves();
    void readControls();
    void readShells();
    void readLaws();

    // 재질마다 — 카드 줄(제목 뺌)을 받아 k 를 채운다. 옮길 수 없으면 bad 에 까닭
    using Rows = std::vector<size_t>;
    void elastic(const Rows& d, int w, Law& k, std::string& bad);
    void rigid(const Rows& d, int w, Law& k, std::string& bad);
    void piecewise(const std::string& name, const Rows& d, int w, Law& k, std::string& bad);
    void kinematic(const Rows& d, int w, Law& k, std::string& bad);
    void mooney(const Rows& d, int w, Law& k, std::string& bad);
    void rubber77(bool ogden, const Rows& d, int w, Law& k, std::string& bad);
    void simplified(const std::string& name, const Rows& d, int w, Law& k, std::string& bad);
    void lowDensityFoam(const Rows& d, int w, Law& k, std::string& bad);
    void viscoelastic(const Rows& d, int w, Law& k, std::string& bad);
    void generalViscoelastic(const std::string& name, const Rows& d, int w, Law& k, std::string& bad);
    void orientedCrack(const Rows& d, int w, Law& k, std::string& bad);

    const Curve* curve(int block, Law& k, std::string& bad, const std::string& what, int lcid = 0);   // 블록으로 — 표는 곡선을 자리로 부른다. lcid 는 없을 때의 말에 쓴다
    int curveBlock(int id) const { const auto it = curveAt.find(id); return it == curveAt.end() ? -1 : it->second; }
    bool harden(Points p, int block, double rate, Law& k, std::string& bad);
    void bilinear(double sigy, double etan, Law& k, std::string& bad);
    bool specimen(const Row& c, int block, Law& k, std::string& bad);
    double testCurve(const Row& a, const Row& s, Law& k, std::string& bad, std::string& of);
    SmallStrain smallRubber(const Rows& d, int w);
    SmallStrain smallFoam(const Rows& d, int w);
    std::optional<SmallStrain> smallFitted(const std::string& name, const Rows& d, int w);
    void setBulk(double g, double pr, Law& k, std::string& bad);
    void smallStrain(double g, Law& k);
    void relax(const Row& t, Law& k) const {                 // 고무 위에 얹는 이완 항 Gi · BETAi
        if (t(0) != 0 && t(1) > 0) k.prony.push_back({t(0), t(1)});
        lost(k, t(0) != 0 && !(t(1) > 0), Cls::Dropped, "감쇠 상수(BETAi)가 없는 이완 항(Gi " + real(t(0)) + ")은 옮기지 않았다");
    }
    void lost(Law& k, bool when, Cls c, const std::string& why) const { if (when) k.notes.push_back({k.block, c, why}); }
};

// ── 곡선 · 표 ───────────────────────────────────────────────────────────────

// *DEFINE_CURVE — 가로 = SFA·(값+OFFA) · 세로 = SFO·(값+OFFO), 배율 0 은 1(Vol_I 130879 · 130791). 표는 VALUE 도 같은 식이다(152767).
void Reader::readCurves() {
    for (size_t b = 0; b < blocks.size(); ++b) {
        const std::string kw = bareTitle(blocks[b].kw);
        const bool isCurve = kw == "*DEFINE_CURVE", pairs = kw == "*DEFINE_TABLE_2D";
        if (starts(kw, "*DEFINE_CURVE_") || starts(kw, "*DEFINE_FUNCTION")) {
            if (const int id = row(blocks[b].data, kw == blocks[b].kw ? 0 : 1, width(b), nullptr).id(0)) ph.formulas.emplace(id, kw);
            continue;
        }
        if (!isCurve && !pairs && kw != "*DEFINE_TABLE") continue;
        const auto& d = blocks[b].data;
        const size_t at = kw == blocks[b].kw ? 0 : 1;
        if (d.size() <= at) continue;
        const int block = static_cast<int>(b);
        std::string bad;
        const Row c = row(d, at, width(b), &bad);
        const int id = c.id(0);
        if (!isCurve) {
            Table t;
            t.block = block;
            const double sf = c(1) == 0 ? 1 : c(1), off = c(2);
            size_t next = b;
            for (size_t i = at + 1; i < d.size(); ++i) {
                const Row r = row(d, i, 20, &bad);
                int curveBlock = -1;
                if (pairs) curveBlock = -r.id(1) - 2;               // 곡선 번호 — 곡선을 다 읽은 뒤에 푼다
                else {                                               // 뒤따르는 *DEFINE_CURVE 와 차례로 짝이다(Vol_I 152614)
                    while (++next < blocks.size() && blocks[next].data.empty()) {}
                    if (next < blocks.size() && bareTitle(blocks[next].kw) == "*DEFINE_CURVE") curveBlock = static_cast<int>(next);
                    else if (bad.empty()) bad = "표의 값 수만큼 곡선이 뒤따르지 않는다";
                }
                t.rows.push_back({sf * (r(0) + off), curveBlock});
            }
            t.bad = bad;
            if (!tables.emplace(id, std::move(t)).second) ph.again[block] = "TBID " + str(id) + kAgain;
            continue;
        }
        Curve k;
        k.id = id;
        k.block = block;
        const double sfa = c(2) == 0 ? 1 : c(2), sfo = c(3) == 0 ? 1 : c(3), offa = c(4), offo = c(5);
        const int sidr = c.id(1), dattyp = c.id(6), lcint = c.id(7);
        for (size_t i = at + 1; i < d.size(); ++i) {
            const Row r = row(d, i, 20, &bad);
            k.p.push_back({sfa * (r(0) + offa), sfo * (r(1) + offo)});
        }
        if (sfa < 0) std::reverse(k.p.begin(), k.p.end());
        if (bad.empty() && k.p.empty()) bad = "점이 없다";
        if (bad.empty() && (dattyp == 1 || dattyp == 6 || dattyp == -2 || dattyp == -100)) bad = "DATTYP " + str(dattyp) + " 은 함수로 읽는 곡선이 아니다 — " +
            (dattyp == 1 ? "가로축이 늘지 않는 (x, y) 자료다" : dattyp == 6 ? "평면 위의 다각형 자료다" : dattyp == -2 ? "직물 재질(*MAT_FABRIC)의 자료다" : "화학 수축 계수를 재는 자료다");
        if (bad.empty() && sidr == 1) bad = "동적 이완에서만 쓰는 곡선이다(SIDR 1)";
        k.relaxes = sidr == 2;
        if (dattyp == 0) k.starts = sfa * offa;
        size_t nudged = 0;
        const double span = k.p.empty() ? 0 : k.p.back().first - k.p.front().first;
        for (size_t i = 1; i < k.p.size() && bad.empty(); ++i) {
            if (k.p[i].first > k.p[i - 1].first) continue;
            if (span <= 0 || k.p[i - 1].first - k.p[i].first > 1e-3 * span) { bad = "가로축이 줄어드는 곡선이다"; break; }
            k.p[i].first = k.p[i - 1].first + 1e-6 * span;
            ++nudged;
        }
        if (nudged) k.notes.push_back({block, Cls::Approx, "가로축이 늘지 않는 점 " + std::to_string(nudged) + " 개를 구간의 1e-6 배 밀었다"});
        if (lcint) k.notes.push_back({block, Cls::Approx, "LCINT " + str(lcint) + " 는 옮기지 않았다 — LS-DYNA 는 곡선을 그 수로 다시 나눠 쓰고, 여기서는 덱의 점을 그대로 적었다"});
        k.bad = bad;
        if (!curveAt.emplace(id, block).second) ph.again[block] = "LCID " + str(id) + kAgain;
        curves.emplace(block, std::move(k));
    }
    for (auto& [id, t] : tables) {
        (void)id;
        for (auto& r : t.rows) {
            if (r.second > -2) continue;
            const auto it = curveAt.find(-r.second - 2);
            if (it != curveAt.end()) r.second = it->second;
            else { if (t.bad.empty()) t.bad = "표가 부르는 " + (ph.formulas.count(-r.second - 2) ? ph.noCurve(-r.second - 2) : "곡선 " + str(-r.second - 2) + " 이 덱에 없다"); r.second = -1; }
        }
        if (t.bad.empty() && t.rows.empty()) t.bad = "표에 값이 없다";
    }
}

const Curve* Reader::curve(int block, Law& k, std::string& bad, const std::string& what, int lcid) {
    const Curve* c = block < 0 ? nullptr : &curves.at(block);
    if (!c || !c->bad.empty()) {
        if (bad.empty()) bad = what + (c ? " 곡선 " + str(c->id) + " 을 쓸 수 없다 — " + c->bad : ph.formulas.count(lcid) ? " — " + ph.noCurve(lcid) : " 곡선이 덱에 없다");
        return nullptr;
    }
    k.curves.insert(block);
    k.notes.insert(k.notes.end(), c->notes.begin(), c->notes.end());
    return c;
}

// 소성 곡선 (소성 변형률, 진응력) — 0 에서 시작하게 하고, 끝을 마지막 기울기로 늘린 점 하나를 붙인다. LS-DYNA 는 재질 곡선을 늘리고(Vol_I 130903)
// Abaqus · ANSYS 는 마지막 응력에 멈춘다(KW *PLASTIC · AN:PLAS)
bool Reader::harden(Points p, int block, double rate, Law& k, std::string& bad) {
    while (p.size() > 1 && p[1].first <= 0) p.erase(p.begin());
    if (p.size() > 1 && p[0].first != 0) {
        const double y0 = p[0].second - p[0].first * (p[1].second - p[0].second) / (p[1].first - p[0].first);
        if (p[0].first > 0) {
            k.notes.push_back({block, Cls::Exact, "첫 점이 소성 변형률 0 이 아니라 첫 두 점의 직선을 0 까지 이어 첫 항복을 정했다(LS-DYNA 와 같다)"});
            p.insert(p.begin(), {0.0, y0});
        } else {
            k.notes.push_back({block, Cls::Exact, "소성 변형률 0 앞의 점을 뺐다"});
            p[0] = {0.0, y0};
        }
    }
    p[0].first = 0;
    for (const auto& q : p)
        if (!(q.second > 0)) { if (bad.empty()) bad = "소성 곡선에 응력이 0 이하인 점이 있다(소성 변형률 " + real(q.first) + ")"; return false; }
    if (p.size() > 1) {
        const auto a = p[p.size() - 2], z = p.back();
        const double slope = (z.second - a.second) / (z.first - a.first), far = std::max(1.0, 2 * z.first);
        if (slope > 0 && z.second - a.second > 1e-9 * z.second) {
            p.push_back({far, z.second + slope * (far - z.first)});
            k.notes.push_back({block, Cls::Exact, "LS-DYNA 는 곡선의 끝을 마지막 기울기로 늘린다 — 소성 변형률 " + real(far) + " 에 늘린 점 하나를 덧붙였다"});
        } else if (slope < 0 && a.second - z.second > 1e-9 * z.second) {
            const double end = std::min(far, z.first + 0.99 * z.second / -slope);
            p.push_back({end, z.second + slope * (end - z.first)});
            k.notes.push_back({block, Cls::Approx, "끝이 내려가는 곡선이다 — LS-DYNA 는 계속 내려가고, 여기서는 소성 변형률 " + real(end) + " 까지만 늘렸다"});
        }
    }
    k.yield.push_back({rate, std::move(p)});
    return true;
}

// SIGY · ETAN — 소성 접선 Ep = E·ETAN/(E-ETAN) (Vol_II 26604 · 19755)
void Reader::bilinear(double sigy, double etan, Law& k, std::string& bad) {
    if (!bad.empty()) return;
    if (!(sigy > 0)) { bad = "항복 응력(SIGY)이 없다"; return; }
    if (etan < 0 || etan >= k.e) { bad = "접선 계수(ETAN)가 0 ~ E 밖이다"; return; }
    Points p{{0.0, sigy}};
    if (etan > 0) p.push_back({1.0, sigy + k.e * etan / (k.e - etan)});
    k.yield.push_back({0, std::move(p)});
}

// ── 재질 ────────────────────────────────────────────────────────────────────

// *MAT_ELASTIC (001) — MID RO E PR DA DB (Vol_II 18222)
void Reader::elastic(const Rows& d, int w, Law& k, std::string& bad) {
    const Row c = row(d, 0, w, &bad);
    k.ro = c(1);
    k.e = c(2);
    k.nu = c(3);
    lost(k, c(4) != 0 || c(5) != 0, Cls::Approx, "보의 감쇠(DA · DB)는 옮기지 않았다");
}

// *MAT_RIGID (020) — CMO 1 전역 · 2 전역 + 지정 점 · 음수 국소 좌표계. CON1 · CON2 는 1 x · 2 y · 3 z · 4 xy · 5 yz · 6 zx · 7 모두(Vol_II 24385 · 24403 · 24429)
void Reader::rigid(const Rows& d, int w, Law& k, std::string& bad) {
    elastic(d, w, k, bad);
    k.notes.clear();
    const Row c = row(d, 0, w, &bad), s = row(d, 1, w, &bad);
    const std::string alias = c.f.size() > 7 ? deckscan::trim(c.f[7]) : std::string();
    double none = 0;                                        // ALIAS 는 이름이거나 번호다 — 0 을 적은 덱은 빈 칸과 같다
    lost(k, c(4) != 0 || c(5) != 0 || c(6) != 0 || (!alias.empty() && !(carryover::realField(alias, none) && none == 0)), Cls::Dropped, "다른 프로그램과의 결합(N · COUPLE · M · ALIAS)은 옮기지 않았다");
    if (d.size() > 2) {
        std::string ignore;
        const Row l = row(d, 2, w, &ignore);
        bool any = false;
        for (size_t i = 0; i < 6; ++i) any = any || l(i) != 0;
        lost(k, any || !ignore.empty(), Cls::Approx, "강체의 출력용 국소 좌표계(Card 3)는 옮기지 않았다");
    }
    const double cmo = s(0);
    if (cmo < 0) { lost(k, true, Cls::Dropped, "국소 좌표계로 건 강체 구속(CMO " + real(cmo) + ")은 옮기지 않았다"); return; }
    if (cmo == 0) return;
    static const char* const axes[8] = {"", "x", "y", "z", "xy", "yz", "zx", "xyz"};
    for (size_t half = 0; half < 2; ++half) {
        const int con = s.id(1 + half);
        if (con < 0 || con > 7) { lost(k, true, Cls::Dropped, "강체 구속 칸 CON" + std::to_string(half + 1) + " " + str(con) + " 은 모르는 값이라 옮기지 않았다"); continue; }
        for (const char* a = axes[con]; *a; ++a) k.fixed[half * 3 + static_cast<size_t>(*a - 'x')] = true;
    }
    if (std::fabs(cmo) >= 2) {
        const Node* n = s.id(3) > 0 ? m.node(s.id(3)) : nullptr;
        k.atPoint = true;
        k.point = n ? std::array<double, 3>{{n->x, n->y, n->z}} : std::array<double, 3>{{s(4), s(5), s(6)}};
        lost(k, s.id(3) > 0 && !n, Cls::Dropped, "강체 구속 점(SPCNID " + str(s.id(3)) + ")이 덱에 없다");
    }
}

// *MAT_PIECEWISE_LINEAR_PLASTICITY (024) — Card 1 MID RO E PR SIGY ETAN FAIL TDEL · Card 2 C P LCSS LCSR VP · Card 3 · 4 EPS · ES (Vol_II 26466 ~ 26720)
void Reader::piecewise(const std::string& name, const Rows& d, int w, Law& k, std::string& bad) {
    k.kind = Law::Kind::Plastic;
    const Row a = row(d, 0, w, &bad), b = row(d, 1, w, &bad), x = row(d, 2, w, &bad), y = row(d, 3, w, &bad);
    k.ro = a(1);
    k.e = a(2);
    k.nu = a(3);
    if (!(k.e > 0) && bad.empty()) bad = "탄성 계수(E)가 0 이하다";
    const std::string option = name.substr(std::string("*MAT_PIECEWISE_LINEAR_PLASTICITY").size());
    k.logRate = option == "_LOG_INTERPOLATION";
    lost(k, !option.empty() && !k.logRate, Cls::Dropped, "옵션 " + option + " 은 옮기지 않았다 — 본체만 옮겼다");
    const double c = b(0), p = b(1), vp = b(4);
    const int lcss = b.id(2), lcsr = std::abs(b.id(3));
    size_t points = 0;
    for (size_t i = 0; i < 8; ++i) if (x(i) != 0 || (i == 0 && y(0) != 0)) points = i + 1;
    bool table = false;
    if (lcss) {
        const auto t = tables.find(lcss);
        if (t != tables.end()) {
            table = true;
            if (!t->second.bad.empty()) { if (bad.empty()) bad = "LCSS 표 " + str(lcss) + " — " + t->second.bad; return; }
            if (t->second.rows.front().first < 0) k.logRate = true;     // 값이 속도의 자연로그다(Vol_II 26665)
            const bool logs = t->second.rows.front().first < 0;
            k.curves.insert(t->second.block);
            double last = -1;
            for (const auto& [v, cb] : t->second.rows) {
                const Curve* cv = curve(cb, k, bad, "LCSS 표의");
                const double rate = logs ? std::exp(v) : v;
                if (rate <= last && bad.empty()) bad = "LCSS 표의 속도가 늘지 않는다";
                last = rate;
                if (!cv || !harden(cv->p, cb, rate, k, bad)) return;
            }
        } else if (const Curve* cv = curve(curveBlock(lcss), k, bad, "LCSS " + str(lcss), lcss)) harden(cv->p, curveBlock(lcss), 0, k, bad);
    } else if (points >= 2) {
        Points q;
        for (size_t i = 0; i < points; ++i) q.push_back({x(i), y(i)});
        for (size_t i = 1; i < q.size(); ++i) if (q[i].first <= q[i - 1].first && bad.empty()) bad = "EPS 점이 늘지 않는다";
        if (bad.empty()) harden(std::move(q), k.block, 0, k, bad);
    } else bilinear(a(4), a(5), k, bad);
    if (!table) {
        if (c > 0 && p > 0) { k.cowperC = c; k.cowperP = p; k.viscoplastic = vp == 1; }
        else lost(k, c != 0 || p != 0, Cls::Approx, "속도 상수 C · P 가운데 하나만 있다 — 둘 다 있어야 뜻이 있어 옮기지 않았다");
        if (lcsr) if (const Curve* cv = curve(curveBlock(lcsr), k, bad, "LCSR " + str(lcsr), lcsr)) k.rateFactor = cv->p;
        if (k.cowperC > 0 && !k.rateFactor.empty()) { k.cowperC = k.cowperP = 0; lost(k, true, Cls::Dropped, "C · P 와 LCSR 을 함께 준 카드다 — LCSR 만 옮겼다"); }
        lost(k, vp == 1 && k.cowperC > 0 && a(4) > 0, Cls::Approx, "VP 1 은 속도로 느는 몫을 SIGY 에만 곱한다(Vol_II 26746) — 여기서는 곡선 전체에 곱해진다");
    }
    if (a(6) > 0 && a(6) < 1e19) k.fail = a(6);
    lost(k, a(6) < 0, Cls::Dropped, "사용자 파괴 루틴(FAIL < 0)은 옮기지 않았다");
    lost(k, a(7) != 0, Cls::Dropped, "시간 간격으로 요소를 지우는 값(TDEL)은 옮기지 않았다");
}

// *MAT_PLASTIC_KINEMATIC (003) — Card 1 MID RO E PR SIGY ETAN BETA · Card 2 SRC SRP FS VP (Vol_II 19629 ~ 19770)
void Reader::kinematic(const Rows& d, int w, Law& k, std::string& bad) {
    k.kind = Law::Kind::Plastic;
    const Row a = row(d, 0, w, &bad), b = row(d, 1, w, &bad);
    k.ro = a(1);
    k.e = a(2);
    k.nu = a(3);
    if (!(k.e > 0) && bad.empty()) bad = "탄성 계수(E)가 0 이하다";
    bilinear(a(4), a(5), k, bad);
    k.iso = a(6);
    if ((k.iso < 0 || k.iso > 1) && bad.empty()) bad = "경화 몫(BETA)이 0 ~ 1 밖이다";
    if (!k.yield.empty() && k.yield[0].p.size() == 1) k.iso = 1;         // 경화가 없으면 두 꼴이 같다
    if (b(0) > 0 && b(1) > 0) { k.cowperC = b(0); k.cowperP = b(1); k.viscoplastic = b(3) == 1; }
    else lost(k, b(0) != 0 || b(1) != 0, Cls::Approx, "속도 상수 SRC · SRP 가운데 하나만 있다 — 둘 다 있어야 뜻이 있어 옮기지 않았다");
    if (b(2) > 0 && b(2) < 1e19) k.fail = b(2);
}

// 단축 시험 곡선(힘 · 늘어난 길이) → 공칭 응력 · 변형률. SGL · SW · ST 0 은 1 로 본다
bool Reader::specimen(const Row& c, int block, Law& k, std::string& bad) {
    const Curve* cv = curve(block, k, bad, "시험", c.id(3));
    if (!cv) return false;
    const double l = c(0) == 0 ? 1 : c(0), area = (c(1) == 0 ? 1 : c(1)) * (c(2) == 0 ? 1 : c(2));
    if (!(l > 0) || !(area > 0)) { if (bad.empty()) bad = "시편 치수(SGL · SW · ST)가 음수다"; return false; }
    for (const auto& q : cv->p) k.test.push_back({q.first / l, q.second / area});
    if (k.test.size() < 2) { if (bad.empty()) bad = "시험 곡선의 점이 둘보다 적다"; return false; }
    return true;
}

void Reader::smallStrain(double g, Law& k) {
    const double b = k.bulk;
    k.nu = b > 0 ? (3 * b - 2 * g) / (2 * (3 * b + g)) : 0.5;
    k.e = 2 * g * (1 + k.nu);
}

// 푸아송비로 준 부피 탄성 — K = 2G(1+ν)/(3(1-2ν)) (Vol_II 27893 · 47447). 0.5 는 비압축(U-P)이다
void Reader::setBulk(double g, double pr, Law& k, std::string& bad) {
    if (!bad.empty()) return;
    if (!(g > 0)) { bad = "고무 상수로 셈한 전단 탄성 계수가 0 이하다"; return; }
    if (!(pr > 0 && pr <= 0.5)) { bad = "고무의 푸아송비(PR " + real(pr) + ")가 0 ~ 0.5 밖이다"; return; }
    if (k.d[0] > 0) k.bulk = 2 / k.d[0];
    else k.bulk = pr < 0.5 ? 2 * g * (1 + pr) / (3 * (1 - 2 * pr)) : 0;
    smallStrain(g, k);
}

// *MAT_MOONEY-RIVLIN_RUBBER (027) — MID RO PR A B REF · SGL SW ST LCID (Vol_II 27787 ~ 27893)
void Reader::mooney(const Rows& d, int w, Law& k, std::string& bad) {
    k.kind = Law::Kind::Rubber;
    const Row a = row(d, 0, w, &bad), s = row(d, 1, w, &bad);
    k.ro = a(1);
    double g = 2 * (a(3) + a(4));
    if (s.id(3)) {
        if (!specimen(s, curveBlock(s.id(3)), k, bad)) return;
        k.fit = "MOONEY-RIVLIN";
        g = 0;
    } else { k.c[0] = a(3); k.c[1] = a(4); }
    if (!k.fit.empty()) {      // 시험 곡선의 작은 변형률 기울기 — 셸의 가로 전단에만 쓴다
        for (size_t i = 1; i < k.test.size(); ++i) if (k.test[i].first >= 0) { g = (k.test[i].second - k.test[i - 1].second) / (k.test[i].first - k.test[i - 1].first) / 3; break; }
    }
    setBulk(g, a(2), k, bad);
    lost(k, a(5) != 0, Cls::Dropped, "기준 형상(REF)은 옮기지 않았다");
    lost(k, a(2) < 0.5, Cls::Approx, "부피 식이 다르다 — LS-DYNA 는 C(III⁻²-1)+D(III-1)², 대상은 K/2·(J-1)² 다. PR " + real(a(2)) + (a(2) < 0.49 ? " 는 0.49 보다도 작아 답이 크게 갈린다" : " 에서 부피가 몇 % 변할 때 압력이 몇 % 다르다"));
}

// *MAT_HYPERELASTIC_RUBBER (077_H) · *MAT_OGDEN_RUBBER (077_O) — 머리 MID RO PR N NV G SIGF REF, PR < 0 이면 Card 2 (Vol_II 47096 ~ 47447 · 47902 ~ 48328)
void Reader::rubber77(bool ogden, const Rows& d, int w, Law& k, std::string& bad) {
    k.kind = Law::Kind::Rubber;
    const Row a = row(d, 0, w, &bad);
    k.ro = a(1);
    const double pr = a(2);
    const int n = a.id(3);
    size_t at = 1;
    if (pr < 0) {
        const Row h = row(d, at++, w, &bad);
        lost(k, h(0) != 0, Cls::Dropped, "이력(TBHYS)은 옮기지 않았다");
        lost(k, h(1) != 0 || h(2) != 0, Cls::Dropped, "이축 · 전단 시험 곡선(LCBI · LCPL)은 옮기지 않았다");
        for (size_t i = 0; i < 3; ++i) k.d[i] = h(5 + i);
    }
    lost(k, a(5) != 0 || a(6) != 0, Cls::Dropped, "주파수와 무관한 마찰 감쇠(G · SIGF)는 옮기지 않았다");
    lost(k, a(7) != 0, Cls::Dropped, "기준 형상(REF)은 옮기지 않았다");
    double g = 0;
    if (n > 0) {
        const Row s = row(d, at++, w, &bad);
        if (s.id(3) <= 0) { if (bad.empty()) bad = "시험 곡선에서 상수를 맞추라는 카드(N " + str(n) + ")인데 곡선 번호(LCID1)가 없다"; return; }
        if (ogden && s(4) != 0 && s(4) != 1) { if (bad.empty()) bad = "단축이 아닌 시험 자료(DATA " + real(s(4)) + ")는 옮기지 않는다"; return; }
        if (!specimen(s, curveBlock(s.id(3)), k, bad)) return;
        k.fit = ogden ? "OGDEN, N=" + str(std::min(n, 6)) : "POLYNOMIAL, N=" + str(n > 2 ? 2 : 1);
        lost(k, s(5) != 0, Cls::Dropped, "이완 곡선(LCID2)은 옮기지 않았다");
        for (size_t i = 1; i < k.test.size(); ++i) if (k.test[i].first >= 0) { g = (k.test[i].second - k.test[i - 1].second) / (k.test[i].first - k.test[i - 1].first) / 3; break; }
    } else if (n < 0) { if (bad.empty()) bad = "온도 의존 꼴(N " + str(n) + ")은 옮기지 않는다"; return; }
    else if (ogden) {
        const Row mu = row(d, at, w, &bad), al = row(d, at + 1, w, &bad);
        at += 2;
        for (size_t i = 0; i < 8; ++i) if (mu(i) != 0 && al(i) != 0) { k.ogden.push_back({mu(i), al(i)}); g += 0.5 * mu(i) * al(i); }
    } else {
        const Row c = row(d, at++, w, &bad);
        if (c(6) != 0) { if (bad.empty()) bad = "상수를 온도 곡선으로 준 꼴(THERML " + real(c(6)) + ")은 옮기지 않는다 — 상수 칸이 곡선 번호다"; return; }
        k.c = {{c(0), c(1), c(3), c(2), c(4), c(5)}};       // 덱은 C10 C01 C11 C20 C02 C30 이다
        g = 2 * (c(0) + c(1));
    }
    const bool friction = !ogden;                            // 077_H 는 Gi BETAi Gj SIGFj VFLAG · 077_O 는 Gi BETAi VFLAG
    for (size_t first = at; at < d.size(); ++at) {
        const Row t = row(d, at, w, &bad);
        if (at == first && t(friction ? 4 : 2) == 1) { lost(k, true, Cls::Dropped, "순간 탄성을 기준으로 한 점탄성(VFLAG 1)은 옮기지 않았다"); break; }
        relax(t, k);
        lost(k, friction && t(2) != 0, Cls::Dropped, "마찰 감쇠(Gj · SIGFj)는 옮기지 않았다");
    }
    setBulk(g, std::fabs(pr), k, bad);
    lost(k, ogden && k.bulk > 0, Cls::Exact, "부피 식이 K(J-1-lnJ) 에서 K/2·(J-1)² 로 바뀐다 — 부피가 거의 그대로(J 가 1 근처)면 같다");
}

namespace {
// 공칭 응력 – 공칭 변형률 곡선의 처음 기울기 — 변형률 0 다음 구간이고, 압축만 있으면 마지막 구간이다
double firstSlope(const Points& p) {
    for (size_t i = 1; i < p.size(); ++i) if (p[i].first > 0 || i + 1 == p.size()) return (p[i].second - p[i - 1].second) / (p[i].first - p[i - 1].first);
    return 0;
}
}

// *MAT_SIMPLIFIED_RUBBER/FOAM (181) — Card 1 MID RO KM MU G SIGF REF PRTEN · Card 2 SGL SW ST LC/TBID TENSION RTYPE AVGOPT PR · (_WITH_FAILURE Card 3) ·
// Card 4 LCUNLD HU SHAPE STOL VISCO HISOUT · Card 5 … Gi BETAi VFLAG (Vol_II 95433 ~ 95777)
//
// 곧 첫 두 줄 — 작은 변형의 탄성과 시험 곡선. 돌려주는 것은 그 곡선의 처음 기울기(0 이면 bad)이고 of 는 그 곡선의 말이다
double Reader::testCurve(const Row& a, const Row& s, Law& k, std::string& bad, std::string& of) {
    k.kind = Law::Kind::Rubber;
    k.ro = a(1);
    const double pr = s(7);
    const bool foam = pr > 0 && pr < 0.49;                  // 힐의 폼 식 — KM 은 시간 간격과 접촉에만 쓴다(Vol_II 95570)
    if (foam) k.kind = Law::Kind::Foam;
    else if (!(a(2) > 0)) { if (bad.empty()) bad = "부피 탄성 계수(KM)가 0 이하다"; return 0; }
    k.bulk = a(2);
    int block = curveBlock(s.id(3));
    of = "시험 곡선 " + str(s.id(3));
    if (const auto t = tables.find(s.id(3)); t != tables.end()) {
        if (!t->second.bad.empty()) { if (bad.empty()) bad = "표 " + str(s.id(3)) + " — " + t->second.bad; return 0; }
        auto r = t->second.rows.begin();
        while (r + 1 != t->second.rows.end() && r->first < 0) ++r;
        k.curves.insert(t->second.block);
        block = r->second;
        lost(k, true, Cls::Approx, "속도마다의 곡선 가운데 가장 느린 것(" + real(r->first) + ") 하나만 옮겼다");
        of = "표 " + str(s.id(3)) + " 의 가장 느린(" + real(r->first) + ") 곡선";
    }
    if (!specimen(s, block, k, bad)) return 0;
    const double slope = firstSlope(k.test);
    if (!(slope > 0)) { bad = "시험 곡선의 처음 기울기가 0 이하다"; return 0; }
    if (foam) { k.e = slope; k.nu = pr; }
    else smallStrain(slope / 3, k);
    return slope;
}

void Reader::simplified(const std::string& name, const Rows& d, int w, Law& k, std::string& bad) {
    const Row a = row(d, 0, w, &bad), s = row(d, 1, w, &bad);
    std::string of;
    if (!(testCurve(a, s, k, bad, of) > 0)) return;
    const std::string option = name.substr(std::string("*MAT_SIMPLIFIED_RUBBER/FOAM").size());
    lost(k, !option.empty(), Cls::Dropped, "옵션 " + option + " 은 옮기지 않았다 — 본체만 옮겼다");
    lost(k, a(3) != 0, Cls::Approx, "감쇠 계수(MU)는 옮기지 않았다");
    lost(k, a(4) != 0 || a(5) != 0, Cls::Dropped, "주파수와 무관한 마찰 감쇠(G · SIGF)는 옮기지 않았다");
    lost(k, a(6) != 0, Cls::Dropped, "기준 형상(REF)은 옮기지 않았다");
    lost(k, a(7) != 0, Cls::Approx, "셸의 인장 푸아송비(PRTEN)는 옮기지 않았다");
    lost(k, s(7) < 0, Cls::Dropped, "부피 점성(PR < 0)은 옮기지 않았다");
    size_t at = 2 + (cards::has(name, "_WITH_FAILURE") ? 1 : 0);
    const Row u = row(d, at++, w, &bad);
    lost(k, u(0) != 0 || (u(1) > 0 && u(1) < 1), Cls::Dropped, "이력 제하(LCUNLD · HU)는 옮기지 않았다 — 같은 곡선으로 되돌아간다");
    if (u(4) != 1) return;                                  // VISCO 0 이면 점탄성 줄이 있어도 쓰이지 않는다(Vol_II 95705)
    for (; at < d.size(); ++at) {
        relax(row(d, at, w, &bad), k);
    }
}

// *MAT_LOW_DENSITY_FOAM (057) — Card 1 MID RO E LCID TC HU BETA DAMP · Card 2 SHAPE FAIL BVFLAG ED BETA1 KCON REF. 압축은 곡선(압축을 양수로 적은 공칭 값) · 인장은 E·ε ·
// 옆으로 퍼지지 않는다 (Vol_II 39024 ~ 39230)
void Reader::lowDensityFoam(const Rows& d, int w, Law& k, std::string& bad) {
    k.kind = Law::Kind::Foam;
    k.lowDensity = true;
    const Row a = row(d, 0, w, &bad), b = row(d, 1, w, &bad);
    k.ro = a(1);
    k.e = a(2);
    if (tables.count(a.id(3))) { if (bad.empty()) bad = "온도마다의 곡선(표 LCID " + str(a.id(3)) + ")은 옮기지 않는다"; return; }
    const Curve* cv = curve(curveBlock(a.id(3)), k, bad, "LCID " + str(a.id(3)), a.id(3));
    if (!cv) return;
    Points p = cv->p;
    while (p.size() > 1 && p[1].first <= 0) p.erase(p.begin());
    if (p.size() < 2) { bad = "압축 곡선의 점이 둘보다 적다"; return; }
    const double y0 = p[0].second - p[0].first * (p[1].second - p[0].second) / (p[1].first - p[0].first);
    if (p[0].first > 0) p.insert(p.begin(), {0.0, 0.0});
    p[0] = {0.0, 0.0};
    lost(k, std::fabs(y0) > 1e-6 * std::fabs(p.back().second), Cls::Approx, "압축 곡선이 변형률 0 에서 응력 " + real(y0) + " 이다 — 0 으로 적었다");
    for (auto q = p.rbegin(); q != p.rend(); ++q) k.test.push_back({-q->first, -q->second});
    if (a(4) > 0 && a(4) < 1e19) { k.cutoff = a(4); k.tear = b(1) == 1; }
    lost(k, a(5) > 0 && a(5) < 1, Cls::Dropped, "이력 제하(HU " + real(a(5)) + " · SHAPE · BETA)는 옮기지 않았다 — 같은 곡선으로 되돌아간다");
    lost(k, true, Cls::Approx, "점성(DAMP " + real(a(7) != 0 ? a(7) : 0.05) + ")과 부피 점성 설정(BVFLAG " + str(b.id(2)) + ")은 옮길 자리가 없다");
    lost(k, b(3) != 0, Cls::Dropped, "속도 효과(ED · BETA1)는 옮기지 않았다");
    lost(k, b(5) != 0, Cls::Approx, "접촉 강성 값(KCON)은 옮기지 않았다");
    lost(k, b(6) != 0, Cls::Dropped, "기준 형상(REF)은 옮기지 않았다");
}

namespace {
const char* const kByHand = ". 큰 변형 거동은 달라지므로(되돌아가는 길 · 속도 · 이완도) 재질은 ANSYS 에서 직접 넣어야 한다";
}

// 181 을 대신할 탄성 — 시험 곡선은 공칭 값이라(Vol_II 95500) 처음 기울기 S 가 작은 변형의 E 다. 고무는 G = S/3 과 KM(선형 부피 탄성 계수)으로 E · ν 를 셈하고,
// 폼(0 < PR < 0.49)은 KM 이 응력에 들지 않아(95570) E = S · ν = PR 이다. 그 값에 드는 칸만 읽는다
SmallStrain Reader::smallRubber(const Rows& d, int w) {
    SmallStrain r;
    Law k;
    std::string of;
    const double slope = testCurve(row(d, 0, w, &r.as.noElastic), row(d, 1, w, &r.as.noElastic), k, r.as.noElastic, of);
    if (r.as.noElastic.empty() && !(k.ro > 0)) r.as.noElastic = "밀도(RO)가 0 이하다";
    r.as.ro = k.ro;
    r.as.e = k.e;
    r.as.pr = k.nu;
    r.curves = k.curves;
    r.as.how = (k.kind == Law::Kind::Foam ? "E 는 " + of + " 의 처음 기울기 " + sixDigits(slope) + " 이고 푸아송비는 카드의 PR 이다"
                                          : "E 와 푸아송비는 " + of + " 의 처음 기울기 " + sixDigits(slope) + "(전단 탄성 계수의 세 배)와 부피 탄성 계수 KM " + sixDigits(k.bulk) + " 에서 셈했다") + kByHand;
    return r;
}

// 상수를 시험 곡선에 맞추는 027(LCID) · 077(N > 0)을 대신할 탄성 — 상수를 카드에 적은 꼴이면 없다. 곡선은 힘 – 게이지 길이의 변화이고 SGL · SW · ST 로 나누면 공칭 값이다
// (Vol_II 27859 · 48115). 비압축 고무의 작은 변형에서 그 처음 기울기는 단축 3G · 이축 6G · 순수 전단(평면 인장) 4G 다. 시험 종류는 027 과 077_H 가 단축뿐이고(47277) 077_O 가
// DATA 로 고르며(48121), 이축 · 평면 곡선을 비중(WBI · WPL)과 함께 주면 LCID1 은 단축이다(47765). 부피는 카드의 PR, 077 의 D1 > 0 이면 K = 2/D1 이다(48055). 그 값에 드는 칸만 읽는다
std::optional<SmallStrain> Reader::smallFitted(const std::string& name, const Rows& d, int w) {
    const bool mooney = name == "*MAT_MOONEY-RIVLIN_RUBBER";
    SmallStrain r;
    std::string& bad = r.as.noElastic;
    const Row a = row(d, 0, w, &bad);
    if (!mooney && a.id(3) <= 0) return std::nullopt;
    const bool extra = !mooney && a(2) < 0;
    const Row h = row(d, 1, w, &bad), s = row(d, extra ? 2 : 1, w, &bad);
    if (mooney && !s.id(3)) return std::nullopt;
    const double lc = s(3);
    if (bad.empty() && (lc < 1 || lc != std::floor(lc))) bad = std::string("시험 곡선의 번호 칸(") + (mooney ? "LCID " : "LCID1 ") + sixDigits(lc) + ")이 곡선 번호가 아니다";
    double times = 3;
    std::string of = "단축", ratio = "세 배";
    const double data = mooney || !bad.empty() ? 0 : s(4);
    if (data != 0 && data != 1 && !(extra && ((h(1) != 0 && h(3) > 0) || (h(2) != 0 && h(4) > 0)))) {
        const bool chosen = name == "*MAT_OGDEN_RUBBER" && !(extra && (h(1) != 0 || h(2) != 0 || h(3) != 0 || h(4) != 0));
        if (chosen && data == 2) { times = 6; of = "등이축"; ratio = "여섯 배"; }
        else if (chosen && data == 3) { times = 4; of = "순수 전단"; ratio = "네 배"; }
        else if (bad.empty()) bad = "시험 곡선이 어떤 시험의 것인지 알 수 없다(DATA " + sixDigits(data) + ")";
    }
    Law k;
    double slope = 0;
    if (bad.empty() && specimen(s, curveBlock(s.id(3)), k, bad) && bad.empty()) {
        slope = firstSlope(k.test);
        if (!(slope > 0)) bad = "시험 곡선의 처음 기울기가 0 이하다";
    }
    if (extra && h(5) > 0) { k.bulk = 2 / h(5); smallStrain(slope / times, k); }
    else {
        k.nu = std::fabs(a(2));
        k.e = 2 * slope / times * (1 + k.nu);
        if (bad.empty() && !(k.nu > 0 && k.nu < 0.5)) bad = "고무의 푸아송비(PR " + sixDigits(a(2)) + ")가 탄성 재질이 받는 0 ~ 0.5 안이 아니다" + (k.nu == 0.5 ? " — 비압축이다" : "");
    }
    r.as.ro = a(1);
    if (bad.empty() && !(r.as.ro > 0)) bad = "밀도(RO)가 0 이하다";
    r.as.e = k.e;
    r.as.pr = k.nu;
    r.curves = k.curves;
    of += " 시험 곡선 " + str(s.id(3)) + " 의 처음 기울기 " + sixDigits(slope) + "(전단 탄성 계수의 " + ratio + ")";
    r.as.how = (k.bulk > 0 ? "E 와 푸아송비는 " + of + "와 부피 탄성 계수 2/D1 = " + sixDigits(k.bulk) + " 에서 셈했다" : "E 는 " + of + "에서 셈했고 푸아송비는 카드의 PR 이다") + kByHand;
    return r;
}

// 057 을 대신할 탄성 — 압축 곡선의 처음 기울기(음해법에서 LS-DYNA 가 E 로 쓰는 값, Vol_II 39062)이고, 그 기울기를 구하지 못하면 카드의 E(인장의 탄성 계수)다.
// 압축해도 옆으로 퍼지지 않아(39155) 푸아송비는 0 이다
SmallStrain Reader::smallFoam(const Rows& d, int w) {
    SmallStrain r;
    std::string no;                                         // 기울기를 구하지 못한 까닭
    const Row a = row(d, 0, w, &r.as.noElastic);
    const int lc = row(d, 0, w, &no).id(3);
    r.as.ro = a(1);
    Law k;
    double slope = 0;
    if (tables.count(lc)) no = "온도마다의 곡선(표)이다";
    else if (const Curve* c = curve(curveBlock(lc), k, no, "LCID " + str(lc), lc)) {
        if (c->p.size() > 1) slope = (c->p[1].second - c->p[0].second) / (c->p[1].first - c->p[0].first);
        if (!(slope > 0)) no = "압축 곡선 " + str(lc) + " 의 처음 기울기가 0 이하다";
    }
    if (slope > 0) r.curves = k.curves;
    const double e = row(d, 0, w, slope > 0 ? &no : &r.as.noElastic)(2);      // 곡선이 있으면 말에만 든다
    r.as.e = slope > 0 ? slope : e;
    if (r.as.noElastic.empty() && !(r.as.ro > 0)) r.as.noElastic = "밀도(RO)가 0 이하다";
    if (r.as.noElastic.empty() && !(r.as.e > 0)) r.as.noElastic = no + " · 카드의 E 도 0 이하다";
    r.as.how = (slope > 0 ? "E 는 압축 곡선 " + str(lc) + " 의 처음 기울기 " + sixDigits(slope) + " 이다(카드의 E " + sixDigits(e) + " 는 인장에만 쓴다)"
                          : "E 는 카드의 E(인장의 탄성 계수)다 — 압축 곡선의 처음 기울기를 구하지 못했다(" + no + ")") + ". 압축해도 옆으로 퍼지지 않는 폼이라 푸아송비 0 이다" + kByHand;
    return r;
}

// *MAT_VISCOELASTIC (006) — MID RO BULK G0 GI BETA · G(t) = GI + (G0-GI)e^(-βt) (Vol_II 20431 ~ 20452)
void Reader::viscoelastic(const Rows& d, int w, Law& k, std::string& bad) {
    k.kind = Law::Kind::Visco;
    const Row a = row(d, 0, w, &bad);
    k.ro = a(1);
    k.bulk = a(2);
    if (bad.empty() && (a(2) < 0 || a(3) < 0 || a(4) < 0 || a(5) < 0)) bad = "음수 칸은 온도 곡선 번호다 — 온도 의존 점탄성은 옮기지 않는다";
    if (bad.empty() && (!(a(2) > 0) || !(a(3) > 0))) bad = "BULK · G0 가 0 이다";
    if (bad.empty() && a(4) > a(3)) bad = "장기 전단 계수(GI)가 순간 값(G0)보다 크다";
    if (!bad.empty()) return;
    if (a(3) > a(4) && a(5) > 0) k.prony.push_back({a(3) - a(4), a(5)});
    smallStrain(a(3), k);
}

// *MAT_GENERAL_VISCOELASTIC (076) — MID RO BULK PCF EF TREF A B · LCID NT BSTART TRAMP LCIDK … · Gi BETAi Ki BETAKi (Vol_II 46712 ~ 46941)
void Reader::generalViscoelastic(const std::string& name, const Rows& d, int w, Law& k, std::string& bad) {
    k.kind = Law::Kind::Visco;
    const Row a = row(d, 0, w, &bad), l = row(d, 1, w, &bad);
    k.ro = a(1);
    k.bulk = a(2);
    const std::string option = name.substr(std::string("*MAT_GENERAL_VISCOELASTIC").size());
    lost(k, !option.empty(), Cls::Dropped, "옵션 " + option + " 은 옮기지 않았다 — 본체만 옮겼다");
    lost(k, a(3) != 0, Cls::Dropped, "인장 압력을 끊는 값(PCF)은 옮기지 않았다");
    lost(k, a(4) != 0, Cls::Dropped, "층을 탄성으로 푸는 값(EF)은 옮기지 않았다");
    lost(k, a(6) != 0 || a(7) != 0, Cls::Dropped, "시간 · 온도 이동(TREF · A · B)은 옮기지 않았다");
    if (l.id(0)) { if (bad.empty()) bad = "이완 곡선(LCID)에서 항을 맞추는 꼴은 옮기지 않는다"; return; }
    lost(k, l(4) != 0, Cls::Dropped, "부피 이완 곡선(LCIDK)은 옮기지 않았다");
    double g0 = 0, longTerm = 0;
    bool bulkTerms = false;
    for (size_t i = option.empty() ? 2 : 3; i < d.size(); ++i) {
        const Row t = row(d, i, w, &bad);
        if ((t(0) < 0 || t(1) < 0) && bad.empty()) bad = "음수 이완 항(Gi · BETAi)이 있다";
        g0 += t(0);
        if (!(t(1) > 0)) longTerm += t(0);
        else if (t(0) != 0) k.prony.push_back({t(0), t(1)});
        bulkTerms = bulkTerms || t(2) != 0;
    }
    if (bad.empty() && (!(k.bulk > 0) || !(g0 > 0))) bad = "BULK 또는 Gi 의 합이 0 이하다";
    if (!bad.empty()) return;
    lost(k, bulkTerms, Cls::Dropped, "부피 이완 항(Ki · BETAKi)은 옮기지 않았다 — BULK 와 더해지는지를 설명서로 확인하지 못했다. 부피 탄성 계수는 BULK 하나다");
    lost(k, longTerm == 0, Cls::Approx, "남는 항(BETA 0)이 없어 오래되면 전단 강성이 0 이 된다 — 이완 항의 비가 1 인 것을 대상이 받는지 확인하지 않았다");
    smallStrain(g0, k);
}

// *MAT_ORIENTED_CRACK (017) — MID RO E PR SIGY ETAN FS PRF · SOFT CVELO (Vol_II 23628 ~ 23773)
void Reader::orientedCrack(const Rows& d, int w, Law& k, std::string& bad) {
    k.kind = Law::Kind::Crack;
    const Row a = row(d, 0, w, &bad), s = row(d, 1, w, &bad);
    k.ro = a(1);
    k.e = a(2);
    k.nu = a(3);
    k.crack = a(6);
    if (!(k.crack > 0) && bad.empty()) bad = "균열 응력(FS)이 없다";
    lost(k, a(4) != 0 || a(5) != 0, Cls::Approx, "균열 전의 소성(SIGY · ETAN)은 옮기지 않았다 — 대상의 균열 재질은 압축에서 탄성이다");
    lost(k, a(7) != 0, Cls::Approx, "균열 뒤 끊는 압력(PRF)은 옮기지 않았다");
    lost(k, (s(0) != 0 && s(0) != 1) || s(1) != 0, Cls::Dropped, "이웃으로 번지는 규칙(SOFT · CVELO)은 옮기지 않았다");
}

void Reader::readLaws() {
    const auto scan = matids::scan(m.deck.lines);
    std::map<size_t, const matids::Set*> setAt;      // 블록 → 그 블록의 첫 묶음
    std::map<size_t, size_t> blockAt;                // 키워드 줄 → 블록 차례
    for (size_t b = 0; b < blocks.size(); ++b) blockAt[blocks[b].kwLine] = b;
    for (const auto& b : scan.blocks) {
        for (const auto& s : b.sets) {
            const auto it = m.materials.find(s.mid);
            const int block = static_cast<int>(blockAt.at(b.keyword));
            if (it != m.materials.end() && it->second.block == block && &s == &b.sets.front()) setAt[static_cast<size_t>(block)] = &s;   // 나머지는 readMaterials 가 말한다
        }
    }
    for (const auto& [mid, mat] : m.materials) {
        const size_t b = static_cast<size_t>(mat.block);
        const auto s = setAt.find(b);
        Rows d;
        const size_t skip = blocks[b].kw == bareTitle(blocks[b].kw) ? 0 : 1;
        for (size_t i = skip; i < blocks[b].data.size(); ++i)
            if (s == setAt.end() || !s->second->exact || (blocks[b].data[i] >= s->second->card1 && blocks[b].data[i] <= s->second->last)) d.push_back(blocks[b].data[i]);
        const int w = width(b);
        Law k;
        k.block = mat.block;
        std::string bad;
        const std::string& n = mat.name;
        auto fitted = [&] { if (auto fit = smallFitted(n, d, w)) ph.small.emplace(mid, std::move(*fit)); };
        if (n == "*MAT_ELASTIC") elastic(d, w, k, bad);
        else if (n == "*MAT_RIGID") { k.kind = Law::Kind::Rigid; rigid(d, w, k, bad); }
        else if (starts(n, "*MAT_PIECEWISE_LINEAR_PLASTICITY")) piecewise(n, d, w, k, bad);
        else if (n == "*MAT_PLASTIC_KINEMATIC") kinematic(d, w, k, bad);
        else if (n == "*MAT_MOONEY-RIVLIN_RUBBER") { mooney(d, w, k, bad); fitted(); }
        else if (n == "*MAT_HYPERELASTIC_RUBBER") { rubber77(false, d, w, k, bad); fitted(); }
        else if (n == "*MAT_OGDEN_RUBBER") { rubber77(true, d, w, k, bad); fitted(); }
        else if (starts(n, "*MAT_SIMPLIFIED_RUBBER/FOAM")) { simplified(n, d, w, k, bad); ph.small.emplace(mid, smallRubber(d, w)); }
        else if (n == "*MAT_LOW_DENSITY_FOAM") { lowDensityFoam(d, w, k, bad); ph.small.emplace(mid, smallFoam(d, w)); }
        else if (n == "*MAT_VISCOELASTIC") viscoelastic(d, w, k, bad);
        else if (starts(n, "*MAT_GENERAL_VISCOELASTIC")) generalViscoelastic(n, d, w, k, bad);
        else if (n == "*MAT_ORIENTED_CRACK") orientedCrack(d, w, k, bad);
        else continue;
        if (bad.empty() && !(k.e > 0)) bad = "탄성 계수(E)가 0 이하다 — 음수면 곡선 번호다";
        if (bad.empty() && !(k.nu > -1 && k.nu <= 0.5)) bad = "푸아송비가 -1 ~ 0.5 밖이다";
        if (bad.empty() && k.nu == 0.5 && k.kind != Law::Kind::Rubber) bad = "푸아송비가 0.5 다";
        lost(k, !(k.ro > 0), Cls::Approx, "밀도가 없는 카드다(RO " + real(k.ro) + ") — 밀도를 적지 않았다");
        if (bad.empty()) ph.laws.emplace(mid, std::move(k));
        else ph.unread.emplace(mid, bad);
    }
}

// ── 단면 · 모래시계 · 해석 설정 ─────────────────────────────────────────────

// SHRF 0 은 기본 1.0 · NIP 0 은 기본 2 (Vol_I 226356 · 226373). *PART_COMPOSITE 는 층마다 한 점(IRPL 103 이면 3 점 심프슨)
void Reader::readShells() {
    for (const auto& [sid, s] : m.sections) {
        const auto& data = blocks[static_cast<size_t>(s.block)].data;
        const size_t at = static_cast<size_t>(std::find(data.begin(), data.end(), s.card1) - data.begin());
        const int w = width(static_cast<size_t>(s.block));
        std::string bad;
        const Row a = row(data, at, w, &bad), b = row(data, at + 1, w, &bad);
        const bool shell = s.keyword == "*SECTION_SHELL", tshell = s.keyword == "*SECTION_TSHELL";
        if (starts(s.keyword, "*SECTION_SOLID")) {
            std::string cells;
            const bool ambient = s.elform == 7 || s.elform == 11 || s.elform == 12;      // AET(셋째 칸)는 이 셋에서만 뜻이 있다(Vol_I 227920)
            for (size_t i = ambient ? 2 : 3; i < a.f.size(); ++i) if (a(i) != 0) cells += (cells.empty() ? "" : " · ") + std::to_string(i + 1) + " 째 칸 " + deckscan::trim(a.f[i]);
            if (!cells.empty()) ph.notes.push_back({s.block, Cls::Approx, "ELFORM 밖의 값은 옮기지 않았다(" + cells + ")"});
        }
        if (!shell && !tshell) continue;
        ShellCard c;
        if (a(2) != 0) c.shrf = a(2);
        c.shear = bad.empty();
        c.points = s.nip > 0 ? s.nip : 2;
        const double quad = a(5);
        if (tshell) {
            c.tshear = a(7);
            if (s.elform == 1 && quad == 0 && c.points % 2 == 0 && c.points <= 4) ++c.points;      // 정식 1 은 가우스 2 → 3 · 4 → 5 로 스스로 바꾼다(Vol_I 229575)
        }
        if (quad < 0) c.lost.push_back("사용자 적분 규칙(QR/IRID " + real(quad) + ")");
        else if (quad == 1) c.lost.push_back("사다리꼴 적분(QR 1)");
        if (a(6) == 1) c.lost.push_back("점마다의 재질 각(ICOMP 1)");
        if (shell) {
            c.nloc = s.nloc;
            c.marea = b(5);
            if (b(6) != 0) c.lost.push_back("두께 변형 처리(IDOF)");
            if (b(7) != 0) c.lost.push_back("변 절점 세트(EDGSET)");
        }
        if (!bad.empty()) c.unread = bad + " — 그 값을 옮기지 않았다";
        if (std::string nip; Row{a.f, &nip}(3) == 0 && !nip.empty()) c.unread += " · NIP 은 기본 2 점으로 두었다";
        ph.shells.emplace(sid, std::move(c));
    }
    for (const auto& [pid, p] : m.parts) {
        if (!p.composite || p.block < 0) continue;
        const auto& data = blocks[static_cast<size_t>(p.block)].data;
        const int w = width(static_cast<size_t>(p.block));
        ShellCard c;
        c.points = 1;
        size_t at = 1;
        if (at < data.size() && starts(deckscan::upper(m.deck.lines[data[at]]), "OPTCARD")) {
            if (row(data, at, w, nullptr).id(1) == 103) c.points = 3;
            ++at;
        }
        const Row a = row(data, at, w, nullptr);
        const std::string& kw = m.deck.blocks[static_cast<size_t>(p.block)].keyword;
        if (a(2) != 0) c.shrf = a(2);
        if (cards::has(kw, "_TSHELL")) c.tshear = a(7);
        else {
            c.nloc = a(3);
            c.marea = a(4);
            if (a(6) != 0) c.lost.push_back("적응 메시(ADPOPT)");
            if (a(7) != 0) c.lost.push_back("열 셸 정식(THSHEL)");
        }
        if (cards::has(kw, "_CONTACT")) { c.lost.push_back("파트의 접촉 값(FS · FD …)"); ++at; }
        bool thermal = false, shearByPly = false;
        for (++at; at < data.size(); ++at) {
            const Row y = row(data, at, w, nullptr);
            const bool one = cards::has(kw, "_LONG");
            thermal = thermal || y(3) != 0 || (!one && y(7) != 0);
            shearByPly = shearByPly || (one && y(5) != 0 && y(5) != 1);
        }
        if (thermal) c.lost.push_back("층의 열 재질(TMID)");
        if (shearByPly) c.lost.push_back("층마다의 가로 전단 배율(SHRFAC)");
        ph.composites.emplace(pid, std::move(c));
    }
}

void Reader::readControls() {
    bool lobatto = false;
    for (size_t b = 0; b < blocks.size(); ++b) {
        const std::string kw = bareTitle(blocks[b].kw);
        const auto& d = blocks[b].data;
        const int w = width(b), block = static_cast<int>(b);
        std::string bad;
        if (kw == "*CONTROL_IMPLICIT_GENERAL") ph.implicit = ph.implicit || row(d, 0, w, nullptr).id(0) != 0;
        else if (kw == "*CONTROL_SHELL") lobatto = lobatto || row(d, 1, w, nullptr).id(1) == 1;
        else if (kw == "*CONTROL_HOURGLASS" && !d.empty()) {
            const Row a = row(d, 0, w, &bad);
            ph.hourglassDefault = {block, a.id(0), a(1), 0, 0};
        } else if (kw == "*HOURGLASS") {
            const size_t step = kw == blocks[b].kw ? 1 : 2;
            for (size_t i = step - 1; i < d.size(); i += step) {
                const Row a = row(d, i, w, &bad);
                ph.hourglass.emplace(a.id(0), Hourglass{block, a.id(1), a(2), a(4), a(5)});
            }
        }
        if (!bad.empty()) ph.notes.push_back({block, Cls::Dropped, bad});
    }
    for (auto& [sid, c] : ph.shells) { (void)sid; c.lobatto = lobatto && c.points >= 3 && c.points <= 10; }
}

}  // namespace

std::string Physics::noCurve(int lcid) const {
    const auto f = formulas.find(lcid);
    if (f == formulas.end()) return std::string(kDeckFault) + "곡선 " + str(lcid) + " 이 덱에 없다";
    return "곡선 " + str(lcid) + " 은 " + f->second + " 로 정의했다 — 점으로 적은 *DEFINE_CURVE 만 옮긴다";
}

Physics readPhysics(const Model& m) {
    Physics ph;
    Reader r{m, ph, cardcut::blocks(m.deck.lines), {}, {}, {}};
    r.readCurves();
    r.readLaws();
    r.readShells();
    r.readControls();
    for (const auto& [id, block] : r.curveAt) ph.curves.emplace(id, std::move(r.curves.at(block)));
    return ph;
}

double meanThickness(const Model& m, uint32_t elem, bool& even) {
    std::array<double, 4> t{};
    even = true;
    if (!m.shellThicknessOf(elem, t)) return 0;
    const int n = shapeCorners(m.elems[elem].shape);
    double sum = 0;
    for (int k = 0; k < n; ++k) { sum += t[static_cast<size_t>(k)]; even = even && t[static_cast<size_t>(k)] == t[0]; }
    return even ? t[0] : sum / n;
}

// ── 재질마다 어떻게 냈나 ────────────────────────────────────────────────────

const Law* Materials::of(int mid) const {
    if (const auto it = written.find(mid); it != written.end()) return it->second;
    const auto it = elastic.find(mid);
    return it == elastic.end() ? nullptr : &it->second;
}

const Material& Materials::substitute(const Model& m, int mid) const {
    const auto it = small.find(mid);
    return it == small.end() ? m.materials.at(mid) : it->second->as;
}

Materials chooseMaterials(const Model& m, const Physics& ph, const std::function<std::string(const Law&)>& cannot, bool small) {
    Materials k;
    for (const auto& [mid, why] : ph.unread) k.why[mid] = why;
    for (const auto& [mid, law] : ph.laws) if (const std::string w = cannot(law); !w.empty()) k.why[mid] = w;
    if (small) for (const auto& [mid, s] : ph.small) if (k.why.count(mid)) k.small[mid] = &s;
    k.plan = planMaterials(m, [&](int mid) { return ph.laws.count(mid) && !k.why.count(mid); }, false, [&](int mid) { return k.substitute(m, mid).noElastic; });
    std::set<int> plain, flow;                              // 요소가 있는 파트가 쓰는 재질 — 여느 파트 · 흐르는 파트
    std::set<int> pids;
    for (const Elem& e : m.elems) if (carriesMaterial(e.family)) pids.insert(e.pid);
    for (const int pid : pids) {
        const auto p = m.parts.find(pid);
        if (p == m.parts.end()) continue;
        for (const int mid : materialsOf(p->second)) {
            (p->second.kind == PartKind::Flow ? flow : plain).insert(mid);
            if (p->second.kind != PartKind::Flow && !m.materials.count(mid)) k.bare.insert(pid);
        }
    }
    for (const auto& [mid, law] : ph.laws) if (!k.why.count(mid) && (plain.count(mid) || !flow.count(mid))) k.written[mid] = &law;
    for (const int mid : k.plan.elastic) {
        const Material& mat = k.substitute(m, mid);
        Law e;
        e.block = m.materials.at(mid).block;
        e.ro = mat.ro;
        e.e = mat.e;
        e.nu = mat.pr;
        k.elastic[mid] = e;
    }
    return k;
}

void ledgerMaterials(Ledger& led, const Model& m, const Physics& ph, const Materials& k, const std::vector<Note>& targetNotes, const std::set<int>& otherCurves) {
    auto say = [&](const Note& n) { led.mark(n.block, n.cls, n.why); };
    for (const Note& n : ph.notes) say(n);
    for (const Note& n : targetNotes) say(n);
    std::set<int> used;                                      // 옮긴 재질이 쓴 곡선 블록
    std::set<int> sampled;                                   // 대신 넣은 탄성을 셈하는 데만 쓴 곡선 블록
    std::set<int> read;                                      // 읽은 재질 블록
    std::map<int, std::set<int>> userOf;                     // MID → 요소가 있는 파트
    std::set<int> springs;                                   // 옮기지 않는 요소(이산 · 안전띠)의 파트가 쓰는 재질
    for (const Elem& e : m.elems) {
        const auto p = m.parts.find(e.pid);
        if (p == m.parts.end()) continue;
        if (e.family == Family::Discrete || e.family == Family::Seatbelt) springs.insert(p->second.mid);
        if (!carriesMaterial(e.family)) continue;
        for (const int mid : p->second.composite ? materialsOf(p->second) : std::set<int>{p->second.mid}) userOf[mid].insert(e.pid);
    }
    auto plainUse = [&](int mid) {
        const auto& pids = userOf.at(mid);
        return std::any_of(pids.begin(), pids.end(), [&](int pid) { return m.parts.at(pid).kind != PartKind::Flow; });
    };
    for (const auto& [mid, mat] : m.materials) {
        read.insert(mat.block);
        if (const auto w = k.written.find(mid); w != k.written.end()) {
            led.wrote(mat.block);
            for (const Note& n : w->second->notes) say(n);
            used.insert(w->second->curves.begin(), w->second->curves.end());
            continue;
        }
        if (const auto w = k.why.find(mid); w != k.why.end()) led.mark(mat.block, Cls::Dropped, w->second);
        if (k.elastic.count(mid)) {
            led.mark(mat.block, Cls::Dropped, elasticNote(k.substitute(m, mid)));
            if (const auto s = k.small.find(mid); s != k.small.end()) sampled.insert(s->second->curves.begin(), s->second->curves.end());
        }
        else if (!userOf.count(mid)) led.mark(mat.block, Cls::Dropped, springs.count(mid) ? "이산 · 안전띠 요소만 쓰는 재질이다 — 그 요소를 옮기지 않아 재질도 적지 않았다" : "이 재질을 쓰는 요소가 없다");
        else led.mark(mat.block, Cls::Dropped, plainUse(mid) ? "대신 넣을 탄성 재질의 값도 읽지 못했다 — " + k.substitute(m, mid).noElastic : std::string(kFlowNote));
    }
    for (size_t b = 0; b < m.deck.blocks.size(); ++b) {
        const Block& bl = m.deck.blocks[b];
        const int i = static_cast<int>(b);
        if (matids::isStructuralKeyword(bareTitle(bl.keyword)) && !bl.empty && !read.count(i)) led.mark(i, Cls::Dropped, "이 재질 카드는 읽지 않았다");
        if (!starts(bl.keyword, "*DEFINE_CURVE") && !starts(bl.keyword, "*DEFINE_TABLE")) continue;
        if (used.count(i) || otherCurves.count(i)) led.wrote(i);
        else if (!bl.empty) led.mark(i, Cls::Dropped, ph.again.count(i) ? ph.again.at(i) : sampled.count(i) ? "처음 기울기로 대신 넣은 탄성을 셈하는 데만 썼다 — 곡선은 적지 않았다" : "옮긴 카드가 쓰지 않는 곡선이다 — 적지 않았다");
    }
    // 상태식 — 그것으로 압력을 구하는 재질에서만 뜻이 있다(Vol_I 216187). 017 은 C1 하나뿐이고 E · PR 의 부피 탄성과 같으면 탄성에 이미 들었다
    std::map<int, int> eosAt;
    for (size_t b = 0; b < m.deck.blocks.size(); ++b) {
        const Block& bl = m.deck.blocks[b];
        if (!starts(bl.keyword, "*EOS_") || bl.empty || bl.begin == bl.end) continue;
        const auto d = cardcut::blocks({m.deck.lines.begin() + static_cast<std::ptrdiff_t>(bl.begin), m.deck.lines.begin() + static_cast<std::ptrdiff_t>(bl.end)}).front().data;
        const size_t at = bareTitle(bl.keyword) == bl.keyword ? 0 : 1;
        if (d.size() <= at) continue;
        std::string bad;
        const Row c{cardcut::cut(m.deck.lines[bl.begin + d[at]], keywordFieldWidth(m.deck.lines[bl.begin], m.deck.fieldWidth) >= 20 ? 20 : 10).f, &bad};
        const int id = c.id(0);
        const double v0 = d.size() > at + 1 ? Row{cardcut::cut(m.deck.lines[bl.begin + d[at + 1]], 10).f, &bad}(1) : 0;
        if (!bad.empty() || id <= 0) { led.mark(static_cast<int>(b), Cls::Dropped, "상태식 번호를 읽지 못했다"); continue; }
        if (!eosAt.emplace(id, static_cast<int>(b)).second) { led.mark(static_cast<int>(b), Cls::Dropped, "같은 EOSID 를 두 번 정의한다"); continue; }
        for (const auto& [mid, pids] : userOf) {
            for (const int pid : pids) {
                const Part& p = m.parts.at(pid);
                if (p.eosid != id) continue;
                const int bi = static_cast<int>(b);
                const auto mat = m.materials.find(mid);
                if (p.kind == PartKind::Flow) { led.mark(bi, Cls::Dropped, kFlowNote); continue; }
                const bool crack = mat != m.materials.end() && mat->second.name == "*MAT_ORIENTED_CRACK";
                if ((ph.laws.count(mid) || ph.unread.count(mid)) && !crack) continue;                     // 상태식을 쓰지 않는 재질이다
                const Law* w = k.of(mid);
                bool only = starts(bareTitle(bl.keyword), "*EOS_LINEAR_POLYNOMIAL") && crack && w && (v0 == 0 || v0 == 1);
                for (size_t i = 1; i < 8 && only; ++i) if (i != 2 && c(i) != 0) only = false;
                const double bulk = w ? w->e / (3 * (1 - 2 * w->nu)) : 0;
                if (only && std::fabs(c(2) - bulk) <= 1e-3 * bulk) { led.mark(bi, Cls::Exact, "C1 하나뿐인 상태식이고 재질의 E · PR 에서 나오는 부피 탄성 계수와 같다 — 탄성에 이미 들었다"); led.wrote(bi); }
                else led.mark(bi, Cls::Dropped, only ? "C1 " + real(c(2)) + " 이 넣은 탄성의 부피 탄성 계수 " + real(bulk) + " 와 다르다 — 상태식은 옮기지 않았다"
                                                     : "이 상태식을 쓰는 재질의 압력을 옮기지 않았다(파트 " + str(pid) + ")");
            }
        }
    }
    for (const auto& [pid, p] : m.parts) {
        if (p.block < 0) continue;
        if (k.bare.count(pid)) led.mark(p.block, Cls::Dropped, "파트 " + str(pid) + " 의 재질 카드가 덱에 없다(MID " + str(p.mid) + ") — 재질 없이 냈다");
        if (k.plan.meshOnly.count(pid)) led.mark(p.block, Cls::Dropped, kFlowNote);
        if (!p.composite && !m.sections.count(p.secid) && std::any_of(userOf.begin(), userOf.end(), [&](const auto& u) { return u.second.count(pid); }))
            led.mark(p.block, Cls::Approx, "섹션 카드(SECID " + str(p.secid) + ")를 덱에서 읽지 못했다 — 요소 정식은 꼴마다의 기본이다");
        if (p.tmid) led.mark(p.block, Cls::Approx, "열 재질(TMID)은 걸지 않았다");
    }
}

std::string materialsJson(const Model& m, const Materials& k) {
    static const char* const names[] = {"elastic", "rigid", "plastic", "rubber", "visco", "crack", "foam"};
    std::string s = "[";
    for (const auto& [mid, mat] : m.materials) {
        const auto w = k.written.find(mid);
        s += (s.size() > 1 ? ", " : "") + std::string("{\"mid\": ") + str(mid) + ", \"card\": " + json::quote(mat.name) + ", \"as\": \"" +
             (w != k.written.end() ? names[static_cast<size_t>(w->second->kind)] : k.elastic.count(mid) ? "substitute_elastic" : "none") + "\"}";
    }
    s += "], \"parts_without_material\": [";
    bool first = true;
    for (const auto* set : {&k.bare, &k.plan.meshOnly}) for (const int pid : *set) { s += (first ? "" : ", ") + str(pid); first = false; }
    return s + "]";
}

}  // namespace solver_export
}  // namespace KooRemapper
