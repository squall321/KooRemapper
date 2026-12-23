// ANSYS 재질 명령 — 가운데 모델의 거동(ExportPhysics)을 MPDATA · TB 로 적는다. 이 박스에 ANSYS 가 없어 문서로만 맞췄다(「CR」 Command Reference 18.2 · 「MR」 Material Reference · 「TH」 Theory Reference 24.2)
#include "export/ExportPhysics.h"
#include "export/ExportTarget.h"         // real

#include <algorithm>
#include <cmath>

namespace KooRemapper {
namespace solver_export {

namespace {

constexpr size_t kMaxPoints = 100;       // CR TB,PLASTIC — KINH 의 TBPT 상한. MISO 도 같게 둔다

// TBDATA — 한 줄에 여섯 값(CR TBDATA)
void data(const std::vector<double>& v, std::vector<std::string>& out) {
    for (size_t i = 0; i < v.size(); i += 6) {
        std::string s = "TBDATA," + std::to_string(i + 1);
        for (size_t k = i; k < std::min(i + 6, v.size()); ++k) s += "," + real(v[k]);
        out.push_back(s);
    }
}

// 점을 상한까지 솎는다 — 양 끝에서 시작해 직선과 가장 멀리 떨어진 점을 하나씩 더한다. 남은 가장 큰 어긋남(응력 비)을 돌려준다
double thin(Points& p, size_t most) {
    if (p.size() <= most) return 0;
    std::vector<size_t> keep{0, p.size() - 1};
    double worst = 0;
    while (true) {
        size_t at = 0;
        worst = 0;
        for (size_t s = 1; s < keep.size(); ++s)
            for (size_t i = keep[s - 1] + 1; i < keep[s]; ++i) {
                const auto &a = p[keep[s - 1]], &b = p[keep[s]];
                const double y = a.second + (b.second - a.second) * (p[i].first - a.first) / (b.first - a.first);
                const double off = std::fabs(p[i].second - y) / p[i].second;
                if (off > worst) { worst = off; at = i; }
            }
        if (keep.size() >= most || !at) break;
        keep.insert(std::lower_bound(keep.begin(), keep.end(), at), at);
    }
    Points q;
    for (const size_t i : keep) q.push_back(p[i]);
    p = std::move(q);
    return worst;
}

}  // namespace

// PR(Programmer's Reference) 3.2.12 · 3.2.13 — 온도 하나(0)의 표. Workbench 의 재질 가져오기가 받는 줄은 이 둘과 TB(BISO) · TBDATA 뿐이다(wb2h_ModelLoadapp.html, 2024 R2)
void ansysProperty(std::vector<std::string>& out, const char* label, int number, double v) {
    out.push_back("MPTEMP,UNBL,1,1,0");
    out.push_back("MPDATA,UNBL,1," + std::string(label) + "," + std::to_string(number) + ",1," + real(v));
}

std::string ansysCannot(const Law& k) {
    if (k.kind == Law::Kind::Crack) return "ANSYS 에는 이 균열 거동을 받는 재질이 없다 — FS " + real(k.crack) + " 를 넘는 주응력은 결과에서 보아야 한다";
    if (k.kind == Law::Kind::Foam) return "이 폼 거동(시험 곡선 그대로)을 받는 재질이 없고, 하이퍼폼 상수를 우리가 맞추지는 않는다";
    if (!k.test.empty()) return "시험 곡선으로 준 고무를 받는 카드(TB,HYPER,,,,RESPONSE · TB,EXPE)가 공칭 값을 받는지 문서로 확인하지 못했다";
    return std::string();
}

std::vector<std::string> ansysMaterial(const Law& k, int number, std::vector<Note>& notes) {
    auto say = [&](Cls c, const std::string& w) { notes.push_back({k.block, c, w}); };
    const std::string id = std::to_string(number);
    std::vector<std::string> out;
    if (k.ro > 0) ansysProperty(out, "DENS", number, k.ro);
    if (k.kind != Law::Kind::Rubber) { ansysProperty(out, "EX", number, k.e); ansysProperty(out, "PRXY", number, k.nu); }
    if (k.kind == Law::Kind::Plastic) {
        Points p = k.yield.front().p;
        const double off = thin(p, kMaxPoints);
        if (off > 0) say(Cls::Approx, "소성 곡선의 점을 " + std::to_string(kMaxPoints) + " 개로 솎았다 — 뺀 점과의 어긋남은 응력의 " + real(std::round(off * 1e6) / 1e4) + " % 안이다");
        const bool rated = k.iso == 0 && k.cowperC > 0;       // MR 8.1 의 조합표 — KINH 와 RATE 는 없고 CHABOCHE · 등방 · RATE 는 있다(8.2.3 의 보기)
        if (rated || (k.iso > 0 && k.iso < 1)) {
            // 이동 몫은 CHABOCHE(C1 항복 응력 · C2 · C3 첫 이동 항), 크기 몫은 MISO (MR 4.4 — 「can be combined with any of the available isotropic hardening models」)
            const double ep = p[1].second - p[0].second;
            out.push_back("TB,CHABOCHE," + id + ",1,1");
            data({p[0].second, (1 - k.iso) * ep, 0}, out);
            for (auto& q : p) q.second = p[0].second + k.iso * (q.second - p[0].second);
            say(Cls::Approx, (rated ? "이동 경화(BETA 0)에 속도 의존(C · P)을 얹는 조합이 ANSYS 문서의 표에 없어" : "섞인 경화(BETA " + real(k.iso) + ")를") + std::string(" CHABOCHE 와 MISO 두 표로 냈다 — CHABOCHE 상수의 뜻이 문서에 그림으로만 있어 확인하지 못했다"));
        }
        const char* kind = k.iso == 0 && !rated ? "KINH" : "MISO";
        out.push_back("TB,PLASTIC," + id + ",1," + std::to_string(p.size()) + "," + kind);
        // CR TBEO — 켜지 않으면 내려가는 구간에서 멈춘다(MR 4.4 「error traps for negative tangent slopes」). TB 와 TBPT 사이에 적는다
        for (size_t i = 1; i < p.size(); ++i) if (p[i].second < p[i - 1].second) {
            out.push_back("TBEO,NEGSLOPE,1");
            say(Cls::Approx, "응력이 내려가는 구간이 있는 소성 곡선이다 — ANSYS 는 그대로는 받지 않아 TBEO,NEGSLOPE 로 켰다(ANSYS 로 확인하지 못했다)");
            break;
        }
        for (const auto& q : p) out.push_back("TBPT,DEFI," + real(q.first) + "," + real(q.second));
        if (k.yield.size() > 1) say(Cls::Dropped, "속도마다의 곡선 가운데 가장 느린 것(" + real(k.yield.front().rate) + ") 하나만 옮겼다 — 속도 의존은 버렸다");
        if (k.cowperC > 0) {
            out.push_back("TB,RATE," + id + ",1,2,PERZYNA");
            data({1 / k.cowperP, k.cowperC}, out);
            if (!k.viscoplastic) say(Cls::Approx, "C · P 의 속도가 다르다 — LS-DYNA 는 전체 변형률 속도(VP 0), PERZYNA 는 소성 변형률 속도다");
        }
        if (!k.rateFactor.empty()) say(Cls::Dropped, "속도 배율 곡선(LCSR)은 옮기지 않았다");
        if (k.fail > 0) say(Cls::Dropped, "파괴 소성 변형률 " + real(k.fail) + " 에서 요소를 지우는 것은 옮기지 않았다");
    }
    if (k.kind == Law::Kind::Rubber) {
        // 상수는 t = 0 의 값이라(MR 점탄성) 이완 항이 있으면 전단 상수를 (G∞+ΣGi)/G∞ 배 한다
        double up = 1;
        for (const auto& t : k.prony) up += t.g / k.g();
        const double d = k.bulk > 0 ? 2 / k.bulk : 0;
        std::vector<double> v;
        if (!k.ogden.empty()) {
            // LS-DYNA 와 같은 Σ μ/α(…) 꼴이다(TH 식 4-170 · 4-171 그림 — μ = ½Σαμ · K = 2/d1)
            for (const auto& q : k.ogden) { v.push_back(q.first * up); v.push_back(q.second); }
            for (size_t i = 0; i < k.ogden.size(); ++i) v.push_back(i == 0 ? d : i < 3 ? k.d[i] : 0);
            out.push_back("TB,HYPER," + id + ",1," + std::to_string(k.ogden.size()) + ",OGDEN");
        } else {
            const size_t n = k.c[5] != 0 ? 9 : k.c[2] != 0 || k.c[3] != 0 || k.c[4] != 0 ? 5 : 2;
            v = {k.c[0] * up, k.c[1] * up};
            if (n > 2) v.insert(v.end(), {k.c[2] * up, k.c[3] * up, k.c[4] * up});
            if (n > 5) v.insert(v.end(), {k.c[5] * up, 0, 0, 0});
            v.push_back(d);
            out.push_back("TB,HYPER," + id + ",1," + std::to_string(n) + ",MOONEY");
        }
        data(v, out);
        for (size_t i = 1; i < 3; ++i) if (k.d[i] != 0 && i >= k.ogden.size()) say(Cls::Dropped, "D" + std::to_string(i + 1) + " 은 옮기지 않았다");
        if (!(k.bulk > 0)) say(Cls::Approx, "비압축(PR 0.5)이라 d 를 0 으로 적었다 — 혼합 u-P 요소(SOLID185 KEYOPT(6) = 1)여야 풀린다");
        if (!k.prony.empty()) say(Cls::Approx, "고무 위에 얹는 이완 응력을 비율로 바꿔 냈다 — 큰 변형률에서는 LS-DYNA(변형률 속도에 비례)와 다르다");
    }
    if (!k.prony.empty()) {
        double total = k.g();
        if (k.kind == Law::Kind::Rubber) for (const auto& t : k.prony) total += t.g;
        std::vector<double> v;
        for (const auto& t : k.prony) { v.push_back(t.g / total); v.push_back(1 / t.beta); }
        out.push_back("TB,PRONY," + id + ",1," + std::to_string(v.size() / 2) + ",SHEAR");
        data(v, out);
    }
    return out;
}

}  // namespace solver_export
}  // namespace KooRemapper
