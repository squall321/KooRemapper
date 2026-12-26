#include "parser/DeckScan.h"   // isKeywordLine — 리더와 같은 1열 키워드 규칙(들여 쓴 `*` 줄은 데이터 · 3차 7판)
#include "stabilize.h"
#include "parser/OutputGuard.h"   // 쓸 파일이 읽는 파일을 덮는지(2026-11-07)
#include "parser/IncludeClosure.h"   // unreadCardWarning — 읽지 않은 인클루드를 말한다([85])
#include "parser/DeckWriter.h"
#include "util/YamlComment.h"
#include "util/YamlUnknownKey.h"   // 모르는 키 경고 한 줄(D12)
#include "contact_helpers.h"
#include "kw_util.h"
#include "cli/ConsoleOutput.h"
#include "core/Platform.h"   // stdinIsTerminal — 물을 사람이 있는지
#include "util/MidNodeOrder.h"   // 옛 차례 10 절점 사면체 경고

#include <string>
#include <fstream>
#include <vector>
#include <climits>
#include <cstdio>
#include <iostream>

// Knowledge graph (lat.md):
//   @lat: [[modules/commands]]
//   @lat: [[commands/stabilize]]

using KooRemapper::ConsoleOutput;

// 값을 감싼 따옴표를 푼다 — 공통 규칙(util/YamlComment.h · 큰따옴표 안 이스케이프 \uXXXX 도 · 작은따옴표 안 '' 는 ' 하나).
//   예전엔 바깥 따옴표만 벗겨 pyKooCAE 가 비 ASCII 경로를 큰따옴표 "\uD55C…" 로 쓰면 그 글자 그대로인 파일을 찾았다(2026-12-03)
static std::string stab_stripQuotes(const std::string& s) {
    return KooRemapper::yamlDecodeQuotedScalar(s);
}

static bool stab_hasShellElements(const std::vector<std::string>& lines) {
    for (const auto& ln : lines) {
        std::string tr = kw_trim(ln);
        if (KooRemapper::deckscan::isKeywordLine(ln))
            if (kw_upper(tr).rfind("*ELEMENT_SHELL", 0) == 0) return true;
    }
    return false;
}

// *CONTROL_CONTACT 의 Card 2 가 없거나 빈 줄이면 card2 를 그 자리에 놓는다. Returns true if inserted.
// 예전엔 빈 줄을 넣었는데 패치가 빈 줄을 건너뛰어 NSBCS·XPENE 가 조용히 빠지고 로그는 OK 였다
static bool stab_ensureControlContactCard2(std::vector<std::string>& lines, const std::string& card2) {
    const kw_CardSlot s = kw_findCard(lines, "*CONTROL_CONTACT", 1);
    if (s.kwLine < 0 || (s.line >= 0 && !kw_trim(lines[s.line]).empty())) return false;
    int w = 10;
    if (s.line < 0) kw_ensureCard(lines, "*CONTROL_CONTACT", w, 1);
    const kw_CardSlot c = kw_findCard(lines, "*CONTROL_CONTACT", 1);
    std::vector<std::string> one{card2};   // card2 는 10 칸 카드로 지었다 — LONG 블록이면 20 칸으로
    KooRemapper::widenGeneratedCards(one, c.w);
    lines[c.line] = one[0];
    return true;
}

static void stab_resolveLevel(StabilizeConfig& cfg) {
    int lv = cfg.level;
    if (lv <= 0) return;

    if (lv >= 1) {
        if (cfg.hgen   < 0) cfg.hgen   = 2;
        if (cfg.rwen   < 0) cfg.rwen   = 2;
        if (cfg.slnten < 0) cfg.slnten = 2;
        if (cfg.rylen  < 0) cfg.rylen  = 2;
    }
    if (lv >= 2) {
        if (cfg.osu        < 0) cfg.osu        = 1;
        if (cfg.inn        < 0) cfg.inn        = 4;
        if (cfg.esortSolid < 0) cfg.esortSolid = 1;
        if (cfg.esortShell < 0) cfg.esortShell = 1;
    }
    if (lv >= 3) {
        if (cfg.tssfac < 0) cfg.tssfac = 0.80;
    }
    if (lv >= 4) {
        if (cfg.ihq < 0) cfg.ihq = 4;
        if (cfg.qh  < 0) cfg.qh  = 0.10;
    }
    if (lv >= 5) {
        if (cfg.bwc   < 0)        cfg.bwc   = 1;
        if (cfg.miter < 0)        cfg.miter = 2;
        if (cfg.irnxx == INT_MIN) cfg.irnxx = -2;
        if (cfg.wrpang < 0)       cfg.wrpang = 10.0;
    }
    if (lv >= 6) {
        if (cfg.orien  < 0) cfg.orien  = 2;
        if (cfg.shlthk < 0) cfg.shlthk = 1;
        if (cfg.xpene  < 0) cfg.xpene  = 2.0;
        if (cfg.islchk < 0) cfg.islchk = 2;
        if (cfg.soft   < 0) cfg.soft   = 1;
        if (cfg.sbopt  < 0) cfg.sbopt  = 2;
        if (cfg.depth  < 0) cfg.depth  = 3;
    }
    if (lv >= 7) {
        if (cfg.tssfac < 0 || cfg.tssfac > 0.67) cfg.tssfac = 0.67;
        if (cfg.bulkQ1 < 0) cfg.bulkQ1 = 1.5;
        if (cfg.bulkQ2 < 0) cfg.bulkQ2 = 0.06;
    }
    if (lv >= 8) {
        cfg.shlthk = 2;
        cfg.soft   = 2;
        cfg.sbopt  = 3;
        cfg.depth  = 5;
        if (cfg.nsbcs  < 0) cfg.nsbcs  = 5;
        if (cfg.enmass < 0) cfg.enmass = 1;
        if (cfg.ignore_ < 0) cfg.ignore_ = 1;
        // ⚠ 예전엔 여기서 MAXPAR 1.15 도 썼다 — 매뉴얼은 MAXPAR 를 SOFT=2 · Mortar 에 쓰지 않는다(V71468-71478 ·
        //   V71751 「MAXPAR on optional Card A is not supported」). SOFT=2 와 함께 쓰면 LS-DYNA 가 버리는 칸이다.
        //   사용자가 maxpar 를 직접 주면 그대로 쓴다.
    }
    if (lv >= 9) {
        cfg.ihq = 6;
        cfg.qh  = 1.0;
    }
    if (lv >= 10) {
        if (cfg.tssfac > 0.60) cfg.tssfac = 0.60;
        if (cfg.nsbcs  > 2)    cfg.nsbcs  = 2;
    }
    if (lv >= 11) {
        if (cfg.erode < 0) cfg.erode = 11;
        cfg.enmass = 2;
        if (cfg.nsbcs  > 1)    cfg.nsbcs  = 1;
        if (cfg.tssfac > 0.55) cfg.tssfac = 0.55;
    }
    if (lv >= 12) {
        if (cfg.tssfac > 0.50) cfg.tssfac = 0.50;
        cfg.bulkQ1 = 2.0;
        cfg.bulkQ2 = 0.10;
    }
}

std::vector<std::string> stab_applyExplicit(
        std::vector<std::string>& lines,
        const StabilizeConfig& cfg) {
    std::vector<std::string> msgs;
    auto tag = [](const std::string& s) { return "[stabilize] " + s; };

    bool hasShell = stab_hasShellElements(lines);
    if (!hasShell) msgs.push_back(tag("Note: No *ELEMENT_SHELL — shell-specific options will be skipped"));

    // ── 1. CONTROL_ENERGY ────────────────────────────────────────────
    if (cfg.hgen >= 0 || cfg.rwen >= 0 || cfg.slnten >= 0 || cfg.rylen >= 0) {
        int h = cfg.hgen   >= 0 ? cfg.hgen   : 2;
        int r = cfg.rwen   >= 0 ? cfg.rwen   : 2;
        int s = cfg.slnten >= 0 ? cfg.slnten : 2;
        int y = cfg.rylen  >= 0 ? cfg.rylen  : 2;
        bool anyMod = false;
        if (!kw_hasKeyword(lines, "*CONTROL_ENERGY")) {
            char buf[90]; snprintf(buf, sizeof(buf), "%10d%10d%10d%10d", h, r, s, y);
            kw_insertBeforeEnd(lines,
                "*CONTROL_ENERGY\n"
                "$     HGEN      RWEN    SLNTEN     RYLEN\n" + std::string(buf));
            msgs.push_back(tag("*CONTROL_ENERGY: HGEN=" + std::to_string(h) +
                               ",RWEN=" + std::to_string(r) + ",SLNTEN=" + std::to_string(s) +
                               ",RYLEN=" + std::to_string(y) + " (inserted)"));
        } else {
            if (cfg.hgen   >= 0 && kw_patchControlField(lines, "*CONTROL_ENERGY",  0, 10, std::to_string(cfg.hgen))   == 2) anyMod = true;
            if (cfg.rwen   >= 0 && kw_patchControlField(lines, "*CONTROL_ENERGY", 10, 10, std::to_string(cfg.rwen))   == 2) anyMod = true;
            if (cfg.slnten >= 0 && kw_patchControlField(lines, "*CONTROL_ENERGY", 20, 10, std::to_string(cfg.slnten)) == 2) anyMod = true;
            if (cfg.rylen  >= 0 && kw_patchControlField(lines, "*CONTROL_ENERGY", 30, 10, std::to_string(cfg.rylen))  == 2) anyMod = true;
            msgs.push_back(tag(std::string("*CONTROL_ENERGY: ") + (anyMod ? "modified" : "OK")));
        }
    }

    // ── 2. CONTROL_ACCURACY ──────────────────────────────────────────
    if (cfg.osu >= 0 || cfg.inn >= 0) {
        bool anyMod = false;
        if (!kw_hasKeyword(lines, "*CONTROL_ACCURACY")) {
            int o = cfg.osu >= 0 ? cfg.osu : 0;
            int n = cfg.inn >= 0 ? cfg.inn : 4;
            char buf[90]; snprintf(buf, sizeof(buf), "%10d%10d", o, n);
            kw_insertBeforeEnd(lines,
                "*CONTROL_ACCURACY\n"
                "$      OSU       INN    PIDOSU\n" + std::string(buf));
            msgs.push_back(tag("*CONTROL_ACCURACY: OSU=" + std::to_string(o) +
                               ",INN=" + std::to_string(n) + " (inserted)"));
        } else {
            if (cfg.osu >= 0 && kw_patchControlField(lines, "*CONTROL_ACCURACY",  0, 10, std::to_string(cfg.osu)) == 2) anyMod = true;
            if (cfg.inn >= 0 && kw_patchControlField(lines, "*CONTROL_ACCURACY", 10, 10, std::to_string(cfg.inn)) == 2) anyMod = true;
            msgs.push_back(tag(std::string("*CONTROL_ACCURACY: ") + (anyMod ? "modified" : "OK")));
        }
    }

    // ── 3. CONTROL_SOLID (ESORT) ──────────────────────────────────────
    if (cfg.esortSolid >= 0) {
        int r = kw_patchControlField(lines, "*CONTROL_SOLID", 0, 10, std::to_string(cfg.esortSolid));
        if (r == 0) {
            char buf[90]; snprintf(buf, sizeof(buf), "%10d", cfg.esortSolid);
            kw_insertBeforeEnd(lines,
                "*CONTROL_SOLID\n"
                "$    ESORT    FMATRX    NIPTETS     SWLOCL     PSFAIL       T10      ICOH     TET13\n" + std::string(buf));
            msgs.push_back(tag("*CONTROL_SOLID: ESORT=" + std::to_string(cfg.esortSolid) + " (inserted)"));
        } else {
            msgs.push_back(tag(std::string("*CONTROL_SOLID: ESORT=") + std::to_string(cfg.esortSolid) +
                               (r == 2 ? " (modified)" : " (OK)")));
        }
    }

    // ── 4. CONTROL_SHELL (WRPANG ESORT IRNXX BWC MITER) ──────────────
    bool needShellCard = (cfg.esortShell >= 0 || cfg.bwc >= 0 || cfg.miter >= 0 ||
                          cfg.irnxx != INT_MIN || cfg.wrpang >= 0);
    if (needShellCard && !hasShell) {
        msgs.push_back(tag("*CONTROL_SHELL: skipped (no shell elements in model)"));
    } else if (needShellCard) {
        bool anyMod = false;
        if (!kw_hasKeyword(lines, "*CONTROL_SHELL")) {
            double wrp = cfg.wrpang     >= 0       ? cfg.wrpang     : 20.0;
            int    es  = cfg.esortShell >= 0       ? cfg.esortShell : 0;
            int    iro = cfg.irnxx      != INT_MIN ? cfg.irnxx      : -1;
            int    bw  = cfg.bwc        >= 0       ? cfg.bwc        : 2;
            int    mi  = cfg.miter      >= 0       ? cfg.miter      : 1;
            char buf[90];
            snprintf(buf, sizeof(buf), "%s%10d%10d%10s%10s%10d%10d",
                     kw_realKeep(wrp, "%10.4f").c_str(), es, iro, "", "", bw, mi);
            kw_insertBeforeEnd(lines,
                "*CONTROL_SHELL\n"
                "$   WRPANG     ESORT     IRNXX    ISTUPD    THEORY       BWC     MITER      PROJ\n" +
                std::string(buf));
            msgs.push_back(tag("*CONTROL_SHELL: inserted"));
        } else {
            if (cfg.wrpang >= 0) {
                const std::string buf = kw_realKeep(cfg.wrpang, "%10.4f");
                if (kw_patchControlField(lines, "*CONTROL_SHELL",  0, 10, buf) == 2) anyMod = true;
            }
            if (cfg.esortShell >= 0 && kw_patchControlField(lines, "*CONTROL_SHELL", 10, 10, std::to_string(cfg.esortShell)) == 2) anyMod = true;
            if (cfg.irnxx != INT_MIN && kw_patchControlField(lines, "*CONTROL_SHELL", 20, 10, std::to_string(cfg.irnxx)) == 2) anyMod = true;
            if (cfg.bwc   >= 0 && kw_patchControlField(lines, "*CONTROL_SHELL", 50, 10, std::to_string(cfg.bwc))   == 2) anyMod = true;
            if (cfg.miter >= 0 && kw_patchControlField(lines, "*CONTROL_SHELL", 60, 10, std::to_string(cfg.miter)) == 2) anyMod = true;
            msgs.push_back(tag(std::string("*CONTROL_SHELL: ") + (anyMod ? "modified" : "OK")));
        }
    }

    // ── 5. CONTROL_TIMESTEP (TSSFAC, ERODE) ──────────────────────────
    if (cfg.tssfac >= 0 || cfg.erode >= 0) {
        bool anyMod = false;
        if (!kw_hasKeyword(lines, "*CONTROL_TIMESTEP")) {
            double ts = cfg.tssfac >= 0 ? cfg.tssfac : 0.9;
            int    er = cfg.erode  >= 0 ? cfg.erode  : 0;
            char buf[90];
            snprintf(buf, sizeof(buf), "       0.0%s         0       0.0       0.0         0%10d         0",
                     kw_realKeep(ts, "%10.6f").c_str(), er);
            kw_insertBeforeEnd(lines,
                "*CONTROL_TIMESTEP\n"
                "$   DTINIT    TSSFAC      ISDO    TSLIMT     DT2MS      LCTM     ERODE     MS1ST\n" +
                std::string(buf));
            msgs.push_back(tag("*CONTROL_TIMESTEP: inserted"));
        } else {
            if (cfg.tssfac >= 0) {
                const std::string buf = kw_realKeep(cfg.tssfac, "%10.6f");
                int r = kw_patchControlField(lines, "*CONTROL_TIMESTEP", 10, 10, buf);
                if (r == 2) anyMod = true;
                msgs.push_back(tag("*CONTROL_TIMESTEP: TSSFAC=" + std::to_string(cfg.tssfac) +
                                   (r == 2 ? " (modified)" : " (OK)")));
            }
            if (cfg.erode >= 0) {
                int r = kw_patchControlField(lines, "*CONTROL_TIMESTEP", 60, 10, std::to_string(cfg.erode));
                if (r == 2) anyMod = true;
                msgs.push_back(tag("*CONTROL_TIMESTEP: ERODE=" + std::to_string(cfg.erode) +
                                   (r == 2 ? " (modified)" : " (OK)")));
            }
        }
    }

    // ── 6. CONTROL_HOURGLASS ─────────────────────────────────────────
    if (cfg.ihq >= 0 || cfg.qh >= 0) {
        bool anyMod = false;
        if (!kw_hasKeyword(lines, "*CONTROL_HOURGLASS")) {
            int    h = cfg.ihq >= 0 ? cfg.ihq : 1;
            double q = cfg.qh  >= 0 ? cfg.qh  : 0.1;
            char buf[90]; snprintf(buf, sizeof(buf), "%10d%s", h, kw_realKeep(q, "%10.4f").c_str());
            kw_insertBeforeEnd(lines,
                "*CONTROL_HOURGLASS\n"
                "$      IHQ        QH\n" + std::string(buf));
            msgs.push_back(tag("*CONTROL_HOURGLASS: IHQ=" + std::to_string(h) +
                               ",QH=" + std::to_string(q) + " (inserted)"));
        } else {
            if (cfg.ihq >= 0 && kw_patchControlField(lines, "*CONTROL_HOURGLASS", 0, 10, std::to_string(cfg.ihq)) == 2) anyMod = true;
            if (cfg.qh  >= 0) {
                const std::string buf = kw_realKeep(cfg.qh, "%10.4f");
                if (kw_patchControlField(lines, "*CONTROL_HOURGLASS", 10, 10, buf) == 2) anyMod = true;
            }
            msgs.push_back(tag(std::string("*CONTROL_HOURGLASS: ") + (anyMod ? "modified" : "OK")));
        }
    }

    // ── 7. CONTROL_CONTACT (Card 1 + Card 2) ─────────────────────────
    bool needCC1 = (cfg.orien >= 0 || cfg.shlthk >= 0 || cfg.islchk >= 0 || cfg.enmass >= 0);
    bool needCC2 = (cfg.nsbcs >= 0 || cfg.xpene  >= 0);
    if (needCC1 || needCC2) {
        bool anyMod = false;
        std::string c2(80, ' ');
        if (cfg.nsbcs >= 0) c2 = kw_setField(c2, 20, 10, std::to_string(cfg.nsbcs));
        if (cfg.xpene >= 0) {
            const std::string buf = kw_realKeep(cfg.xpene, "%10.4f");
            c2 = kw_setField(c2, 40, 10, buf);
        }
        if (!kw_hasKeyword(lines, "*CONTROL_CONTACT")) {
            std::string c1(80, ' ');
            if (cfg.islchk >= 0) c1 = kw_setField(c1, 20, 10, std::to_string(cfg.islchk));
            if (cfg.shlthk >= 0) c1 = kw_setField(c1, 30, 10, std::to_string(cfg.shlthk));
            if (cfg.orien  >= 0) c1 = kw_setField(c1, 60, 10, std::to_string(cfg.orien));
            if (cfg.enmass >= 0) c1 = kw_setField(c1, 70, 10, std::to_string(cfg.enmass));
            kw_insertBeforeEnd(lines,
                "*CONTROL_CONTACT\n"
                "$    SLSFAC    RWPNAL    ISLCHK    SHLTHK    PENOPT    THKCHG     ORIEN    ENMASS\n" + c1 + "\n"
                "$    USRSTR    USRFRC     NSBCS    INTERM     XPENE     SSTHK      ECDT   TIEDPRJ\n" + c2);
            msgs.push_back(tag("*CONTROL_CONTACT: inserted"));
        } else {
            if (cfg.islchk >= 0 && kw_patchControlField(lines, "*CONTROL_CONTACT", 20, 10, std::to_string(cfg.islchk)) == 2) anyMod = true;
            if (cfg.shlthk >= 0 && kw_patchControlField(lines, "*CONTROL_CONTACT", 30, 10, std::to_string(cfg.shlthk)) == 2) anyMod = true;
            if (cfg.orien  >= 0 && kw_patchControlField(lines, "*CONTROL_CONTACT", 60, 10, std::to_string(cfg.orien))  == 2) anyMod = true;
            if (cfg.enmass >= 0 && kw_patchControlField(lines, "*CONTROL_CONTACT", 70, 10, std::to_string(cfg.enmass)) == 2) anyMod = true;
            if (needCC2 && stab_ensureControlContactCard2(lines, c2)) {
                anyMod = true;
            } else if (needCC2) {
                if (cfg.nsbcs >= 0 && kw_patchControlField(lines, "*CONTROL_CONTACT", 20, 10, std::to_string(cfg.nsbcs), 1) == 2) anyMod = true;
                if (cfg.xpene >= 0) {
                    const std::string buf = kw_realKeep(cfg.xpene, "%10.4f");
                    if (kw_patchControlField(lines, "*CONTROL_CONTACT", 40, 10, buf, 1) == 2) anyMod = true;
                }
            }
            msgs.push_back(tag(std::string("*CONTROL_CONTACT: ") + (anyMod ? "modified" : "OK")));
        }
    }

    // ── 8. CONTROL_BULK_VISCOSITY (forced override) ────────────────────
    if (cfg.bulkQ1 >= 0 || cfg.bulkQ2 >= 0) {
        bool anyMod = false;
        if (!kw_hasKeyword(lines, "*CONTROL_BULK_VISCOSITY")) {
            double q1 = cfg.bulkQ1 >= 0 ? cfg.bulkQ1 : 1.5;
            double q2 = cfg.bulkQ2 >= 0 ? cfg.bulkQ2 : 0.06;
            char buf[90]; snprintf(buf, sizeof(buf), "%s%s", kw_realKeep(q1, "%10.4f").c_str(), kw_realKeep(q2, "%10.4f").c_str());
            kw_insertBeforeEnd(lines,
                "*CONTROL_BULK_VISCOSITY\n"
                "$       Q1        Q2\n" + std::string(buf));
            msgs.push_back(tag("*CONTROL_BULK_VISCOSITY: Q1=" + std::to_string(q1) +
                               ",Q2=" + std::to_string(q2) + " (inserted)"));
        } else {
            if (cfg.bulkQ1 >= 0) {
                const std::string buf = kw_realKeep(cfg.bulkQ1, "%10.4f");
                if (kw_patchControlField(lines, "*CONTROL_BULK_VISCOSITY",  0, 10, buf) == 2) anyMod = true;
            }
            if (cfg.bulkQ2 >= 0) {
                const std::string buf = kw_realKeep(cfg.bulkQ2, "%10.4f");
                if (kw_patchControlField(lines, "*CONTROL_BULK_VISCOSITY", 10, 10, buf) == 2) anyMod = true;
            }
            msgs.push_back(tag(std::string("*CONTROL_BULK_VISCOSITY: ") + (anyMod ? "modified (forced)" : "OK")));
        }
    }

    // ── 9. Per-contact optional cards (Card A: SOFT/SBOPT/DEPTH/MAXPAR; Card C: IGNORE) ──
    bool needPerContact = (cfg.soft >= 0 || cfg.sbopt >= 0 || cfg.depth >= 0 ||
                           cfg.maxpar >= 0 || cfg.ignore_ >= 0);
    if (needPerContact) {
        stab_applyPerContact(lines, cfg, msgs);
    }

    return msgs;
}

int runStabilize(const std::string& yamlFile, ConsoleOutput& console) {
    {   // 탭으로 들여쓴 YAML 은 블록이 통째로 무너져 조용히 아무 일도 안 했다 — 파싱 전에 거른다
        std::string tabLine;
        if (KooRemapper::yamlScanTabIndent(yamlFile, tabLine)) {
            console.error(KooRemapper::yamlTabIndentMessage("stabilize", tabLine));
            return 1;
        }
    }
    KooRemapper::YamlIn f(yamlFile);   // 논리 줄 — 여러 줄 값을 이어 읽는다(2026-12-04)
    if (!f.is_open()) { console.error(f.error().empty() ? std::string("Cannot open: " + yamlFile) : f.error()); return 1; }
    KooRemapper::yamlSkipBOM(f);   // 윈도우 편집기가 붙인 BOM 이 첫 키를 망가뜨렸다

    std::string configDir;
    size_t lastSlash = yamlFile.find_last_of("/\\");
    if (lastSlash != std::string::npos) configDir = yamlFile.substr(0, lastSlash);

    std::string modelFile, outputFile;
    StabilizeConfig cfg;
    cfg.mode = "explicit";
    // D12(2026-12-03) — 아는 키 표(아래 분기가 읽는 그대로). 모르는 키는 경고 한 줄 · rc 그대로
    KooRemapper::YamlKeyGuard keyGuard("stabilize", {"model", "output", "stabilize", "level", "confirm_erosion", "tssfac", "erode",
        "ihq", "qh", "osu", "inn", "esort_solid", "esort_shell", "bwc", "miter", "irnxx", "wrpang", "orien", "shlthk", "enmass",
        "islchk", "xpene", "nsbcs", "soft", "sbopt", "depth", "maxpar", "ignore", "bulk_q1", "bulk_q2", "hgen", "rwen", "slnten",
        "rylen"});
    std::string negatives;   // 음수를 적은 칸 — 쓰지 않는다(2026-12-26 부터 말한다). irnxx 만 -1 · -2 가 뜻이 있는 값이다

    std::string ln;
    while (std::getline(f, ln)) {
        if (!ln.empty() && ln.back()=='\r') ln.pop_back();
        std::string tr = kw_trim(ln);
        if (tr.empty() || tr[0]=='#') continue;
        size_t cp = tr.find(':');
        if (cp == std::string::npos) continue;
        std::string key = kw_trim(tr.substr(0, cp));
        if (auto m = keyGuard.check(key); !m.empty()) console.warning(m);   // D12
        // 예전엔 따옴표를 떼지 않아 stabilize: "explicit" 가 Unknown mode, output: "x.k" 가 '"x.k"' 파일이 됐다
        std::string val = stab_stripQuotes(kw_trim(KooRemapper::yamlStripComment(tr.substr(cp+1))));
        // 빈 값은 글 칸 · 참거짓 칸에서만 「안 준 것」 이다 — 수 칸의 빈 값(`level:` · `tssfac:`)은 아래 수 읽기가 rc 1 로 알린다(2026-12-13 결정
        //   「사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1」 · U4 — 예전엔 수 칸의 빈 값도 말없이 건너뛰어 기본값으로 돌았다)
        if (val.empty() && (key == "model" || key == "output" || key == "stabilize" || key == "confirm_erosion")) continue;

        // 수 칸은 값 전체가 수일 때만 받는다(사용자 결정 Q3 · U4 — 못 읽으면 「<키> 를 수로 읽지 못했다」 rc 1). 예전엔 try { std::stoi ·
        //   std::stod } catch(...) {} 가 앞머리 수만 읽거나(「1,5」 → 1) 못 읽은 값을 기본값으로 떨어뜨렸다(rc 0)
        auto parseInt  = [&](int& v)    { v = KooRemapper::yamlInt(key, val); const bool shellNormal = key == "irnxx" && v >= -2; kw_addNegative(negatives, key, shellNormal ? 0 : v); if (key == "irnxx" && !shellNormal) v = INT_MIN; };
        auto parseDbl  = [&](double& v) { v = KooRemapper::yamlReal(key, val); kw_addNegative(negatives, key, v); };
        auto parseBool = [&](bool& v)   { v = KooRemapper::yamlBool(key, val, v); };

        if      (key == "model")           modelFile = val;
        else if (key == "output")          outputFile = val;
        else if (key == "stabilize")       cfg.mode = val;
        else if (key == "level") {
            // 예전엔 -1 은 조용한 no-op, 13/99 는 stab_resolveLevel 에서 12 로 클램프됐다.
            // 0 은 문서(examples/explicit/full_manual.yaml)에 적힌 수동 모드 —
            // 레벨 기본값을 얹지 않고 여기 적은 값만 쓴다.
            // 값 전체가 정수(「5,0」 · 「1.5」 도 rc 1 — 예전 std::stoi 는 앞머리 5 · 1 을 받았다). 글은 수 칸 한 규칙에 범위 안내를 붙인다
            int lv = 0;
            {
                bool ok = false;
                const long long n = KooRemapper::yamlIntegerValue(KooRemapper::yamlDecodeQuotedScalar(val), ok);
                if (!ok || n < INT_MIN || n > INT_MAX) {
                    console.error("[stabilize] level 를 수로 읽지 못했다 — '" + val + "'(정수 0~12 — 0 = 수동)");
                    return 1;
                }
                lv = static_cast<int>(n);
            }
            if (lv < 0 || lv > 12) {
                console.error("stabilize: level must be 0~12, 0 = manual (got " +
                              std::to_string(lv) + ")");
                return 1;
            }
            cfg.level = lv;
        }
        else if (key == "confirm_erosion") parseBool(cfg.confirmErosion);
        else if (key == "tssfac")          parseDbl(cfg.tssfac);
        else if (key == "erode")           parseInt(cfg.erode);
        else if (key == "ihq")             parseInt(cfg.ihq);
        else if (key == "qh")              parseDbl(cfg.qh);
        else if (key == "osu")             parseInt(cfg.osu);
        else if (key == "inn")             parseInt(cfg.inn);
        else if (key == "esort_solid")     parseInt(cfg.esortSolid);
        else if (key == "esort_shell")     parseInt(cfg.esortShell);
        else if (key == "bwc")             parseInt(cfg.bwc);
        else if (key == "miter")           parseInt(cfg.miter);
        else if (key == "irnxx")           parseInt(cfg.irnxx);
        else if (key == "wrpang")          parseDbl(cfg.wrpang);
        else if (key == "orien")           parseInt(cfg.orien);
        else if (key == "shlthk")         parseInt(cfg.shlthk);
        else if (key == "enmass")          parseInt(cfg.enmass);
        else if (key == "islchk")          parseInt(cfg.islchk);
        else if (key == "xpene")           parseDbl(cfg.xpene);
        else if (key == "nsbcs")           parseInt(cfg.nsbcs);
        else if (key == "soft")            parseInt(cfg.soft);
        else if (key == "sbopt")           parseInt(cfg.sbopt);
        else if (key == "depth")           parseInt(cfg.depth);
        else if (key == "maxpar")          parseDbl(cfg.maxpar);
        else if (key == "ignore")          parseInt(cfg.ignore_);
        else if (key == "bulk_q1")         parseDbl(cfg.bulkQ1);
        else if (key == "bulk_q2")         parseDbl(cfg.bulkQ2);
        else if (key == "hgen")            parseInt(cfg.hgen);
        else if (key == "rwen")            parseInt(cfg.rwen);
        else if (key == "slnten")          parseInt(cfg.slnten);
        else if (key == "rylen")           parseInt(cfg.rylen);
    }

    if (modelFile.empty())  { console.error("stabilize YAML: 'model' not specified");  return 1; }
    if (outputFile.empty()) { console.error("stabilize YAML: 'output' not specified"); return 1; }

    auto resolvePath = [&](const std::string& p) -> std::string {
        return KooRemapper::yamlResolvePath(configDir, p);   // YAML 폴더 기준(절대 경로는 그대로)
    };
    std::string modelPath  = resolvePath(modelFile);
    std::string outputPath = resolvePath(outputFile);
    // ★쓰기 관문(2026-11-07 · output_guard) — 쓸 파일이 설정 · 모델 · 그 인클루드와 같은 파일이면 열기 전에 거절한다
    if (KooRemapper::output_guard::refuse("stabilize", {outputPath}, KooRemapper::output_guard::configAndModel(yamlFile, modelPath), console)) return 1;

    if (!negatives.empty())
        console.warning(kw_negativeIgnoredNote("stabilize", negatives,
            (cfg.level > 0 ? "level " + std::to_string(cfg.level) + " 이 정한 값을 쓴다(level 이 정하지 않는 칸은 덱의 값 그대로)" : std::string("덱의 값을 그대로 둔다")) +
            ". LS-DYNA 카드에서 음수에 뜻이 있는 칸도 받지 않는다(irnxx 의 -1 · -2 만 받는다)"));
    stab_resolveLevel(cfg);

    if (cfg.erode > 0 && !cfg.confirmErosion) {   // 0(끄기)은 묻지 않고 쓴다 — 확인은 요소를 지우는 쪽만(2026-12-23)
        console.warning("[stabilize] ERODE=" + std::to_string(cfg.erode) +
                        " will allow element deletion during the simulation.");
        std::string answer;
        if (KooRemapper::Platform::stdinIsTerminal()) {
            console.println("[stabilize] Add 'confirm_erosion: true' to YAML to skip this prompt.");
            std::cout << "Apply ERODE? [y/N]: " << std::flush;
            std::getline(std::cin, answer);
        } else {   // ★터미널이 아니면 묻지 않는다(2026-12-23) — 예전엔 열어 둔 파이프에서 답을 끝없이 기다렸다. 물음의 기본값(N)으로 간다
            console.warning("[stabilize] 표준 입력이 터미널이 아니라 묻지 않고 기본값(N)으로 간다 — ERODE 를 넣지 않는다. 넣으려면 YAML 에 confirm_erosion: true 를 적으십시오");
        }
        for (auto& c : answer) c = (char)std::tolower((unsigned char)c);
        if (answer != "y" && answer != "yes") {
            cfg.erode = -1;
            console.println("[stabilize] ERODE skipped.");
        }
    }

    console.println("[stabilize] Mode  : " + cfg.mode);
    console.println("[stabilize] Model : " + modelPath);
    console.println("[stabilize] Output: " + outputPath);
    if (cfg.level > 0)
        console.println("[stabilize] Level : " + std::to_string(cfg.level));

    std::vector<std::string> lines;
    {
        std::ifstream mf(modelPath);
        if (!mf.is_open()) { console.error("Cannot open model: " + modelPath); return 1; }
        KooRemapper::yamlSkipBOM(mf);   // 맨 앞 BOM 은 건너뛴다(주 덱 리더와 같다) — 산출에 싣지 않는다
        std::string l;
        while (std::getline(mf, l)) {
            if (!l.empty() && l.back()=='\r') l.pop_back();
            lines.push_back(l);
        }
    }
    if (const std::string w = KooRemapper::midorder::tet10OrderWarning(modelPath); !w.empty()) console.warning("[stabilize] " + w);
    if (const std::string w = KooRemapper::include_closure::unreadCardWarning(modelPath, {"*CONTROL_ACCURACY", "*CONTROL_BULK_VISCOSITY", "*CONTROL_CONTACT",
            "*CONTROL_ENERGY", "*CONTROL_HOURGLASS", "*CONTROL_SHELL", "*CONTROL_SOLID", "*CONTROL_TIMESTEP", "*CONTACT"}); !w.empty())
        console.warning("[stabilize] " + w);

    if (cfg.mode != "explicit") {
        console.error("Unknown stabilize mode: " + cfg.mode + " (only 'explicit' supported)");
        return 1;
    }
    auto msgs = stab_applyExplicit(lines, cfg);
    for (const auto& m : msgs) console.println(m);

    {
        KooRemapper::DeckWriter fout_w(outputPath, KooRemapper::deck_newline::detect(modelPath));
        if (!fout_w.ok()) { console.error("Cannot write: " + outputPath); return 1; }
        std::ostream& fout = fout_w.stream();
        for (const auto& l : lines) fout << l << "\n";
        fout_w.close();
    }

    console.println("[stabilize] Done -> " + outputPath);
    return 0;
}

void stab_applyPerContact(std::vector<std::string>& lines,
                           const StabilizeConfig& cfg,
                           std::vector<std::string>& msgs) {
    auto tag = [](const std::string& s) { return "[stabilize] " + s; };
    auto contacts = ct_parseContacts(lines);
    int modCount = 0;
    // ⚠ 번호로 돈다 — 예전엔 range-for 로 돌면서 그 목록을 다시 파싱해 덮어써 반복자가 무효가 됐다(미정의 동작).
    //   다시 파싱해도 접촉 수 · 차례는 그대로다(선택 카드 줄만 바뀐다).
    for (size_t k = 0; k < contacts.size(); ++k) {
        auto& ct = contacts[k];
        ContactDef merged = ct;
        bool changed = false;
        if (cfg.soft >= 0 || cfg.sbopt >= 0 || cfg.depth >= 0 || cfg.maxpar >= 0) {
            merged.hasCardA = true;
            // 매뉴얼 Remark 2 — SOFT=2 는 tiebreak 에 구현돼 있지 않다. 그 접촉에는 SOFT 를 2 로 바꾸지 않는다.
            if (cfg.soft >= 0 && !(cfg.soft == 2 && ct.hasTiebreak)) { merged.soft = cfg.soft; changed = true; }
            else if (cfg.soft == 2 && ct.hasTiebreak)
                msgs.push_back(tag("*CONTACT[" + std::to_string(ct.index) + "] (TIEBREAK): SOFT=2 는 tiebreak 에 구현돼 있지 않아 "
                                   "SOFT 는 그대로 둔다(매뉴얼 Remark 2)"));
            if (cfg.sbopt  >= 0) { merged.sbopt  = cfg.sbopt;  changed = true; }
            if (cfg.depth  >= 0) { merged.depth  = cfg.depth;  changed = true; }
            if (cfg.maxpar >= 0) { merged.maxpar = cfg.maxpar; changed = true; }
        }
        if (cfg.ignore_ >= 0) {
            merged.hasCardA = true; merged.hasCardB = true; merged.hasCardC = true;
            merged.ignore_ = cfg.ignore_;
            changed = true;
        }
        if (changed) {
            // 선택 카드 줄만 바꾼다(Card 4 · THRM 은 그대로). 자리를 확정할 수 없는 접촉은 건드리지 않고 말한다.
            std::string why;
            if (!ct_modifyOptionalCards(lines, ct, merged, &why)) {
                msgs.push_back(tag("*CONTACT[" + std::to_string(ct.index) + "]: 건드리지 않았다 — " + why));
                continue;
            }
            contacts = ct_parseContacts(lines);
            modCount++;
        }
    }
    if (modCount > 0)
        msgs.push_back(tag(std::to_string(modCount) + " contact(s) updated (Card A/C options)"));
    else if (!contacts.empty())
        msgs.push_back(tag("Per-contact options: all contacts already up to date"));
    else
        msgs.push_back(tag("Per-contact options: no *CONTACT_* found in model"));
}
