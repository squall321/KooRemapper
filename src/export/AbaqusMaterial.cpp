// Abaqus 재질 카드 — 가운데 모델의 거동(ExportPhysics)을 *MATERIAL 아래 줄로 적는다. 「KW」 는 Keywords Reference Guide 2016, 「UG」 는 Analysis User's Guide 2016
#include "export/ExportPhysics.h"
#include "export/ExportTarget.h"         // real

#include <algorithm>
#include <cmath>

namespace KooRemapper {
namespace solver_export {

namespace {

std::string row(std::initializer_list<double> v) {
    std::string s;
    for (const double x : v) s += (s.empty() ? "" : ", ") + real(x);
    return v.size() == 1 ? s + "," : s;
}
// 상수 목록 — 한 줄에 여덟(KW *HYPERELASTIC 「Exactly eight data values should be given on each line」)
void eight(const std::vector<double>& v, std::vector<std::string>& out) {
    for (size_t i = 0; i < v.size(); i += 8) {
        std::string s;
        for (size_t k = i; k < std::min(i + 8, v.size()); ++k) s += (k > i ? ", " : "") + real(v[k]);
        out.push_back(s);
    }
}

void plastic(const Law& k, std::vector<std::string>& out, std::vector<Note>& notes) {
    auto say = [&](Cls c, const std::string& w) { notes.push_back({k.block, c, w}); };
    const Points& first = k.yield.front().p;
    if (k.iso < 1 && (k.iso > 0 || k.cowperC > 0)) {
        // 섞인 경화 — 이동 몫 C = (1-BETA)Ep(γ 0) · 크기 몫 SIGY + BETA·Ep·εp (KW *PLASTIC 43705 · *CYCLIC HARDENING 15503).
        // *RATE DEPENDENT 는 HARDENING=KINEMATIC 에 못 붙고 COMBINED 에 붙는다(KW 45826) — BETA 0 에 C · P 가 있으면 크기 몫 0 의 섞인 경화다
        const double ep = first[1].second - first[0].second;
        out.push_back("*PLASTIC, HARDENING=COMBINED, DATA TYPE=PARAMETERS, NUMBER BACKSTRESSES=1");
        out.push_back(row({first[0].second, (1 - k.iso) * ep, 0}));
        out.push_back("*CYCLIC HARDENING");
        for (const auto& q : first) out.push_back(row({first[0].second + k.iso * (q.second - first[0].second), q.first}));
    } else {
        const std::string kind = k.iso == 0 ? "*PLASTIC, HARDENING=KINEMATIC" : "*PLASTIC";
        for (size_t i = 0; i < k.yield.size(); ++i) {
            // 가장 느린 속도 아래는 그 곡선 그대로다(Vol_II 26655) — 속도 0 에 같은 곡선을 먼저 적는다
            for (int again = i == 0 && k.yield.size() > 1 && k.yield[0].rate > 0 ? 0 : 1; again < 2; ++again) {
                out.push_back(kind + (again && k.yield[i].rate > 0 ? ", RATE=" + real(k.yield[i].rate) : ""));
                for (const auto& q : k.yield[i].p) out.push_back(row({q.second, q.first}));
            }
        }
        if (k.yield.size() > 1) say(Cls::Approx, "속도마다의 곡선은 소성 변형률 속도로 고른다 — LS-DYNA 는 VP 1 이 아니면 전체 변형률 속도다");
    }
    if (k.cowperC > 0) {
        out.push_back("*RATE DEPENDENT, TYPE=POWER LAW");
        out.push_back(row({k.cowperC, k.cowperP}));
        if (!k.viscoplastic) say(Cls::Approx, "C · P 의 속도가 다르다 — LS-DYNA 는 전체 변형률 속도(VP 0), Abaqus 는 소성 변형률 속도다");
    } else if (!k.rateFactor.empty()) {
        out.push_back("*RATE DEPENDENT, TYPE=YIELD RATIO");
        for (const auto& q : k.rateFactor) out.push_back(row({q.second, q.first}));
        say(Cls::Approx, "속도 배율 곡선(LCSR)의 속도가 다르다 — LS-DYNA 는 전체 변형률 속도, Abaqus 는 소성 변형률 속도다");
    }
    if (k.fail > 0) {
        out.push_back("*DAMAGE INITIATION, CRITERION=DUCTILE");
        out.push_back(row({k.fail, 0, 0}));
        out.push_back("*DAMAGE EVOLUTION, TYPE=DISPLACEMENT");
        out.push_back("0.,");
        say(Cls::Approx, "파괴 소성 변형률 " + real(k.fail) + " 은 연성 손상(삼축도와 무관 · 바로 끊어짐)으로 냈다 — 적분점마다 재므로 요소가 지워지는 때가 조금 다르다");
    }
}

void rubber(const Law& k, std::vector<std::string>& out, std::vector<Note>& notes) {
    auto say = [&](Cls c, const std::string& w) { notes.push_back({k.block, c, w}); };
    const double d1 = k.bulk > 0 ? 2 / k.bulk : 0;
    const std::string longTerm = k.prony.empty() ? "" : ", MODULI=LONG TERM";
    if (!k.test.empty()) {
        // 시험 곡선 — 솔리드 · 셸의 MARLOW 는 인장이나 압축 한쪽만 받는다(UG 22.5.1)
        Points tension{{0.0, 0.0}}, press;
        for (const auto& q : k.test) { if (q.first > 0) tension.push_back(q); else if (q.first < 0) press.push_back(q); }
        for (size_t i = 1; i < k.test.size(); ++i) {         // 곡선이 0 에서 지나는 응력 — 0 이 아니면 말한다
            const auto &a = k.test[i - 1], &b = k.test[i];
            if (a.first > 0 || b.first < 0) continue;
            const double y = a.second - a.first * (b.second - a.second) / (b.first - a.first);
            if (std::fabs(y) > 1e-6 * std::max(std::fabs(k.test.front().second), std::fabs(k.test.back().second))) say(Cls::Approx, "시험 곡선이 변형률 0 에서 응력 " + real(y) + " 이다 — 0 으로 적었다");
            break;
        }
        const bool marlow = k.fit.empty();
        const bool useTension = tension.size() > 1;
        press.push_back({0.0, 0.0});
        out.push_back(marlow ? "*HYPERELASTIC, MARLOW" + longTerm
                             : "*HYPERELASTIC, " + k.fit + ", TEST DATA INPUT" + longTerm + (k.bulk > 0 ? ", POISSON=" + real(k.nu) : ""));
        out.push_back("*UNIAXIAL TEST DATA");
        if (!marlow) tension.erase(tension.begin());         // 맞추는 식에는 (0, 0) 을 넘기지 않는다
        if (marlow || press.size() < 2 || !useTension) for (const auto& q : useTension ? tension : press) out.push_back(row({q.second, q.first}));
        else {
            press.pop_back();
            for (const auto& q : press) out.push_back(row({q.second, q.first}));
            for (const auto& q : tension) out.push_back(row({q.second, q.first}));
        }
        if (marlow) {
            // 부피 — p = K(1-J) 직선의 두 점 (KW *VOLUMETRIC TEST DATA 59947)
            out.push_back("*VOLUMETRIC TEST DATA");
            out.push_back("0., 1.");
            out.push_back(row({0.05 * k.bulk, 0.95}));
            say(Cls::Approx, "단축 시험 곡선은 그대로지만 이축 · 전단 거동을 정하는 식이 다르다(LS-DYNA 오그덴 꼴 · Abaqus MARLOW). 곡선 끝 밖을 늘리는 법도 문서로 확인하지 못했다");
            if (useTension && press.size() > 1) say(Cls::Approx, "시험 곡선의 압축 쪽 점 " + std::to_string(press.size() - 1) + " 개는 넘기지 않았다 — Abaqus 는 솔리드 · 셸에 인장이나 압축 한쪽만 받고 다른 쪽은 스스로 셈한다");
        } else say(Cls::Approx, "시험 곡선에서 상수를 맞추는 일을 Abaqus 에 맡겼다 — 맞추는 법과 항이 LS-DYNA 와 다르다");
    } else if (!k.ogden.empty()) {
        // μ_abaqus = MU·ALPHA/2 — LS-DYNA 는 Σ MU/ALPHA(…), Abaqus 는 Σ 2μ/α²(…) (Vol_II 48328 · ccx 설명서 *HYPERELASTIC)
        const size_t n = std::min<size_t>(6, k.ogden.size());
        std::vector<double> v;
        for (size_t i = 0; i < n; ++i) { v.push_back(0.5 * k.ogden[i].first * k.ogden[i].second); v.push_back(k.ogden[i].second); }
        for (size_t i = 0; i < n; ++i) v.push_back(i == 0 ? d1 : i < 3 ? k.d[i] : 0);
        out.push_back("*HYPERELASTIC, OGDEN, N=" + std::to_string(n) + longTerm);
        eight(v, out);
        if (n < k.ogden.size()) say(Cls::Dropped, "오그덴 항이 여섯보다 많다 — 앞의 여섯만 적었다");
        for (size_t i = std::max<size_t>(1, n); i < 3; ++i) if (k.d[i] != 0) say(Cls::Dropped, "D" + std::to_string(i + 1) + " 은 옮기지 않았다 — 항 수보다 많다");
    } else {
        const int n = k.c[5] != 0 || k.d[2] != 0 ? 3 : k.c[2] != 0 || k.c[3] != 0 || k.c[4] != 0 || k.d[1] != 0 ? 2 : 1;
        std::vector<double> v{k.c[0], k.c[1]};
        if (n > 1) v.insert(v.end(), {k.c[2], k.c[3], k.c[4]});
        if (n > 2) v.insert(v.end(), {k.c[5], 0, 0, 0});
        for (int i = 0; i < n; ++i) v.push_back(i ? k.d[static_cast<size_t>(i)] : d1);
        out.push_back(n == 1 ? "*HYPERELASTIC, MOONEY-RIVLIN" + longTerm : "*HYPERELASTIC, POLYNOMIAL, N=" + std::to_string(n) + longTerm);
        eight(v, out);
    }
    if (!(k.bulk > 0)) say(Cls::Approx, "비압축(PR 0.5)이라 D1 을 0 으로 적었다 — Abaqus/Explicit 은 받지 않고 Standard 는 하이브리드 요소(C3D8H …)를 권한다");
}

// 폼 — 057 은 Explicit 에 같은 뜻의 재질이 있다(KW 12.4). 암시 해석과 181 의 폼 갈래는 하이퍼폼 식에 맞추라고 시험 자료를 넘긴다(KW 8.7 — 압축은 음수로 적는다)
void foam(const Law& k, bool implicit, std::vector<std::string>& out, std::vector<Note>& notes) {
    auto say = [&](Cls c, const std::string& w) { notes.push_back({k.block, c, w}); };
    if (k.lowDensity && !implicit) {
        out.push_back("*LOW DENSITY FOAM" + (k.cutoff > 0 ? ", TENSION CUTOFF=" + real(k.cutoff) + (k.tear ? ", FAIL=YES" : "") : std::string()));
        out.push_back("*UNIAXIAL TEST DATA, DIRECTION=TENSION");
        out.push_back("0., 0.");
        out.push_back(row({k.e, 1}));
        out.push_back("*UNIAXIAL TEST DATA, DIRECTION=COMPRESSION");
        for (auto q = k.test.rbegin(); q != k.test.rend(); ++q) out.push_back(row({q->first < 0 ? -q->second : 0, q->first < 0 ? -q->first : 0}));
        say(Cls::Approx, "*LOW DENSITY FOAM 으로 냈다 — Abaqus 의 이 재질은 변형이 이완 시간만큼 늦게 따라온다(계수를 적지 않아 Abaqus 의 기본값). Abaqus/Explicit 의 솔리드에서만 풀린다");
        for (size_t i = 1; i < k.test.size(); ++i)
            if (k.test[i].second == k.test[i - 1].second) { say(Cls::Approx, "압축 곡선에 응력이 같은 이웃 점이 있다 — Abaqus 는 응력을 늘어나는 차례로 적으라고 한다(KW 57920) · 같은 값을 받는지는 확인하지 못했다"); break; }
        if (k.tear) say(Cls::Approx, "인장 한계(TC)에서 LS-DYNA 는 인장 응력만 0 으로 내리고 Abaqus 는 요소를 지운다");
        return;
    }
    Points p;
    for (const auto& q : k.test) if (q.first != 0) p.push_back(q);
    out.push_back("*HYPERFOAM, N=" + std::to_string(std::min<size_t>(3, std::max<size_t>(1, p.size() / 2))) + ", TEST DATA INPUT, POISSON=" + real(k.nu) + (k.prony.empty() ? "" : ", MODULI=LONG TERM"));
    out.push_back("*UNIAXIAL TEST DATA");
    for (const auto& q : p) out.push_back(row({q.second, q.first}));
    say(Cls::Approx, "시험 곡선을 하이퍼폼 식에 맞추는 일을 Abaqus 에 맡겼다 — 고원 뒤 급히 굳는 폼 곡선은 세 항으로 최대 13 % 어긋났다(압축만 · 우리 셈). 맞춘 결과를 .dat 에서 보아야 한다");
    if (k.lowDensity) {
        say(Cls::Approx, "압축 자료만 넘겼다 — 인장은 E 의 직선이 아니라 맞춘 식을 따른다(암시 해석에는 *LOW DENSITY FOAM 이 없다)");
        if (k.cutoff > 0) say(Cls::Dropped, "인장 한계(TC " + real(k.cutoff) + ")는 옮기지 않았다");
    }
}

}  // namespace

std::string abaqusCannot(const Law& k, bool implicit) {
    if (k.kind == Law::Kind::Crack && implicit) return "Abaqus 의 균열 재질(*BRITTLE CRACKING)은 Explicit 에만 있고 이 덱은 암시 해석이다";
    if (k.lowDensity && !implicit)
        for (size_t i = 1; i < k.test.size(); ++i)
            if (k.test[i].second < k.test[i - 1].second) return "압축 곡선의 응력이 줄어드는 구간이 있다 — Abaqus 의 *LOW DENSITY FOAM 은 늘어나는 차례만 받는다(KW 57920)";
    return std::string();
}

std::vector<std::string> abaqusMaterial(const Law& k, const std::string& name, double size, bool implicit, std::vector<Note>& notes) {
    auto say = [&](Cls c, const std::string& w) { notes.push_back({k.block, c, w}); };
    std::vector<std::string> out;
    // 속도 사이를 LS-DYNA 처럼 — Abaqus/Explicit 의 기본은 로그라 꼭 적는다(KW *MATERIAL 37111)
    out.push_back("*MATERIAL, NAME=" + name + (k.yield.size() > 1 ? std::string(", STRAIN RATE REGULARIZATION=") + (k.logRate ? "LOGARITHMIC" : "LINEAR") : ""));
    if (k.ro > 0) { out.push_back("*DENSITY"); out.push_back(row({k.ro})); }
    if (k.kind == Law::Kind::Rubber) rubber(k, out, notes);
    else if (k.kind == Law::Kind::Foam) foam(k, implicit, out, notes);
    else {
        out.push_back(k.kind == Law::Kind::Visco && !k.prony.empty() ? "*ELASTIC, MODULI=INSTANTANEOUS" : "*ELASTIC");
        out.push_back(row({k.e, k.nu}));
    }
    if (k.kind == Law::Kind::Plastic) plastic(k, out, notes);
    if (!k.prony.empty()) {
        // 고무는 얹는 응력이라 장기 상수에 비율 gi = Gi/(G∞+ΣGi) 로 적는다(Vol_II 47391 · KW *VISCOELASTIC 59258)
        double total = k.g();
        if (k.kind == Law::Kind::Rubber || k.kind == Law::Kind::Foam) {
            for (const auto& t : k.prony) total += t.g;
            say(Cls::Approx, "고무 위에 얹는 이완 응력을 비율로 바꿔 냈다 — 큰 변형률에서는 LS-DYNA(변형률 속도에 비례)와 다르다");
        }
        out.push_back("*VISCOELASTIC, TIME=PRONY");
        for (const auto& t : k.prony) out.push_back(row({t.g / total, 0, 1 / t.beta}));
    }
    if (k.kind == Law::Kind::Crack) {
        // 균열 뒤 응력을 0 으로 — LS-DYNA 는 20 걸음(물리량이 아니다). 요소가 저장한 늘음(FS/E × 가장 짧은 변)의 두 배만큼 벌어지면 0 이 되게 했다
        const double strain = 2 * k.crack / k.e;
        out.push_back("*BRITTLE CRACKING, TYPE=DISPLACEMENT");
        out.push_back(row({k.crack, 0}));
        out.push_back(row({0, strain * size}));
        out.push_back("*BRITTLE SHEAR, TYPE=RETENTION FACTOR");
        out.push_back("1., 0.");
        out.push_back(row({0, strain}));
        say(Cls::Approx, "최대 주응력이 FS 를 넘으면 갈라지는 것까지 같다. LS-DYNA 는 응력을 20 걸음에 0 으로 내리는데 그 걸음 수를 적을 자리가 없어 벌어짐 " + real(strain * size) +
                             "(가장 짧은 변 × 2·FS/E)에서 0 이 되게 했다 — 쓰는 사람이 정해야 하는 값이다");
        say(Cls::Approx, "둘째 방향까지 갈라지면 유체처럼 되는 거동은 없다. 이 재질은 Abaqus/Explicit 에서만 풀린다");
    }
    return out;
}

}  // namespace solver_export
}  // namespace KooRemapper
