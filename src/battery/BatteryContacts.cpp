#include "BatteryContacts.h"
#include "BatteryWriter.h"
#include "BatteryIds.h"
#include <algorithm>
#include <ostream>
#include <cmath>
#include <cstdio>
#include <vector>

// Knowledge graph (lat.md):
//   @lat: [[modules/battery]]

namespace bat {

// ─────────────────────────────────────────────────────────────
// Helper: write CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID
//   SSTYP=3 (part set), MSTYP=3 (part set)
// ─────────────────────────────────────────────────────────────
static void writeA2S(std::ostream& out, int cid, const std::string& title,
                     int ssid, int msid, int sstyp, int mstyp,
                     double sofscl, double sst, double mst, int depth) {
    char buf[256];
    // Header
    out << "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID\n";
    snprintf(buf, sizeof(buf), "$ %s\n%10d\n", title.c_str(), cid);
    out << buf;

    // Card 1: SSID MSID SSTYP MSTYP SBOXID MBOXID SPR MPR
    out << "$#      ssid      msid     sstyp     mstyp    sboxid    mboxid       spr       mpr\n";
    snprintf(buf, sizeof(buf),
             "%10d%10d%10d%10d%10d%10d%10d%10d\n",
             ssid, msid, sstyp, mstyp, 0, 0, 0, 0);
    out << buf;

    // Card 2: VDC=20 suppresses contact oscillations during DR
    out << "$#       fs        fd        dc        vc       vdc    penchk        bt        dt\n"
        << fldG(0.0) << fldG(0.0) << fldG(0.0) << fldG(0.0) << fldG(20.0)
        << iField(0) << fldG(0.0) << fldG(1.0e20) << "\n";

    // Card 3: SFS SFM SST MST SFST SFMT FSF VSF
    out << "$#      sfs       sfm       sst       mst      sfst      sfmt       fsf       vsf\n";
    snprintf(buf, sizeof(buf),
             "%10.3f%10.3f%s%s%10.3f%10.3f%10.3f%10.3f\n",
             1.0, 1.0, keepF(sst, "%10.4f").c_str(), keepF(mst, "%10.4f").c_str(), 1.0, 1.0, 1.0, 1.0);
    out << buf;

    // Card A: SOFT SOFSCL LCIDAB MAXPAR SBOPT DEPTH BSORT FRCFRQ — SBOPT 는 정수 칸(Vol_I Card A 형 I)이다. 예전엔 「     3.000」 으로
    //   썼다(3차 5판 L-17 · LS-PrePost 는 3 으로 읽는다 — LS-DYNA 로는 못 쟀다). 권취 · 자기 접촉도 같다. DEPTH 는 contact.depth(3차 6판)
    out << "$#    soft    sofscl    lcidab    maxpar     sbopt     depth     bsort    frcfrq\n";
    snprintf(buf, sizeof(buf),
             "%10d%s%10d%10.4f%10d%10d%10d%10d\n",
             1, kw_realNear(sofscl, "%10.4f", 10, 1e-2).c_str(), 0, 1.375, 3, depth, 0, 1);
    out << buf;

    // Card B · C(2026-11-08 · 6차 검토 P2) — 매뉴얼 차례(Vol_I *CONTACT 「Data cards」: ID · Card 1~3 · Optional Card A · B · C)와 꼴.
    //   Card C 를 쓰려면 Card B 가 와야 한다 — Card B 는 기본값(PENMAX 0.0 = 형의 기본 · 나머지 0). Card C 의 IGNORE=1 은 처음 겹침을
    //   따라간다(automatic 접촉). ★예전엔 MPP Card 1 꼴(IGNORE BCKT LCBCKT NS2TRK INITITR …)을 Card B 자리에 써서 LS-DYNA 가
    //   PENMAX=1 로 읽고 IGNORE 는 먹지 않았다
    out << "$#  penmax    thkopt    shlthk     snlog      isym     i2d3d    sldthk    sldstf\n";
    snprintf(buf, sizeof(buf), "%10.4f%10d%10d%10d%10d%10d%10.4f%10.4f\n", 0.0, 0, 0, 0, 0, 0, 0.0, 0.0);
    out << buf;
    out << "$#    igap    ignore    dprfac    dtstif     edgek              flangl   cid_rcf\n";
    snprintf(buf, sizeof(buf), "%10d%10d%10.4f%10.4f%10.4f%10s%10.4f%10d\n", 1, 1, 0.0, 0.0, 0.0, "", 0.0, 0);
    out << buf;
}

// ─────────────────────────────────────────────────────────────
// Helper: write CONTACT_AUTOMATIC_SINGLE_SURFACE_ID
// ─────────────────────────────────────────────────────────────
static void writeASS(std::ostream& out, int cid, const std::string& title,
                     int ssid, int sstyp, double sofscl, double sst, int depth) {
    char buf[256];
    out << "*CONTACT_AUTOMATIC_SINGLE_SURFACE_ID\n";
    snprintf(buf, sizeof(buf), "$ %s\n%10d\n", title.c_str(), cid);
    out << buf;

    // Card 1: SSID MSID SSTYP MSTYP SBOXID MBOXID SPR MPR
    out << "$#      ssid      msid     sstyp     mstyp    sboxid    mboxid       spr       mpr\n";
    snprintf(buf, sizeof(buf),
             "%10d%10d%10d%10d%10d%10d%10d%10d\n",
             ssid, 0, sstyp, 0, 0, 0, 0, 0);
    out << buf;

    // Card 2: VDC=20 suppresses contact oscillations during DR
    out << "$#       fs        fd        dc        vc       vdc    penchk        bt        dt\n"
        << fldG(0.0) << fldG(0.0) << fldG(0.0) << fldG(0.0) << fldG(20.0)
        << iField(0) << fldG(0.0) << fldG(1.0e20) << "\n";

    // Card 3
    out << "$#      sfs       sfm       sst       mst      sfst      sfmt       fsf       vsf\n";
    snprintf(buf, sizeof(buf),
             "%10.3f%10.3f%s%s%10.3f%10.3f%10.3f%10.3f\n",
             1.0, 1.0, keepF(sst, "%10.4f").c_str(), keepF(sst, "%10.4f").c_str(), 1.0, 1.0, 1.0, 1.0);
    out << buf;

    // Card A: SOFT=2 (segment-based, more stable for thin elements) · DEPTH 는 contact.depth(3차 6판)
    out << "$#    soft    sofscl    lcidab    maxpar     sbopt     depth     bsort    frcfrq\n";
    snprintf(buf, sizeof(buf),
             "%10d%s%10d%10.4f%10d%10d%10d%10d\n",
             2, kw_realNear(sofscl, "%10.4f", 10, 1e-2).c_str(), 0, 1.375, 3, depth, 0, 1);
    out << buf;

    // Card B · C(2026-11-08 · 6차 검토 P2) — 매뉴얼 차례(Vol_I *CONTACT 「Data cards」: ID · Card 1~3 · Optional Card A · B · C)와 꼴.
    //   Card C 를 쓰려면 Card B 가 와야 한다 — Card B 는 기본값(PENMAX 0.0 = 형의 기본 · 나머지 0). Card C 의 IGNORE=1 은 처음 겹침을
    //   따라간다(automatic 접촉). ★예전엔 MPP Card 1 꼴(IGNORE BCKT LCBCKT NS2TRK INITITR …)을 Card B 자리에 써서 LS-DYNA 가
    //   PENMAX=1 로 읽고 IGNORE 는 먹지 않았다
    out << "$#  penmax    thkopt    shlthk     snlog      isym     i2d3d    sldthk    sldstf\n";
    snprintf(buf, sizeof(buf), "%10.4f%10d%10d%10d%10d%10d%10.4f%10.4f\n", 0.0, 0, 0, 0, 0, 0, 0.0, 0.0);
    out << buf;
    out << "$#    igap    ignore    dprfac    dtstif     edgek              flangl   cid_rcf\n";
    snprintf(buf, sizeof(buf), "%10d%10d%10.4f%10.4f%10.4f%10s%10.4f%10d\n", 1, 1, 0.0, 0.0, 0.0, "", 0.0, 0);
    out << buf;
}

// ─────────────────────────────────────────────────────────────
// Helper: CONTACT_TIED_SHELL_EDGE_TO_SURFACE_BEAM_OFFSET_ID — 떨어진 두 셸 면을 그 틈 그대로 묶는다
//   셸끼리는 회전까지 묶는 이 꼴을 쓴다(Vol_I 11-125 비고 5). OpenRadioss 도 이 꼴이면 아래 거리로 묶는다(TYPE2) — SURFACE_TO_SURFACE_OFFSET 은 두께가
//   음수면 닿은 뒤에야 묶는 TYPE10 이 되었다(재 봄 2026-12-27)
//   SSID = slave part PID, MSID = master part PID (SSTYP=MSTYP=3=part)
//   gap = 두 중심면의 거리. 묶는 거리는 Card 3 의 두께가 음수면 0.60 × (|SST| + |MST|) 하나다(Vol_I 11-125) — 틈의 1.1 배가 되게 적는다
//   (2026-12-27 · 사용자 결정 — 예전 *CONTACT_TIED_SURFACE_TO_SURFACE 는 두께로만 정한 거리가 틈보다 짧아 tier 0 부터 묶이지 않았고, 묶이는
//   tier -1 에서는 파우치 절점을 전극 면까지 옮겼다)
// ─────────────────────────────────────────────────────────────
static void writeTied(std::ostream& out, int cid, const std::string& title,
                      int slavePid, int masterPid, double gap) {
    char buf[256];
    out << "*CONTACT_TIED_SHELL_EDGE_TO_SURFACE_BEAM_OFFSET_ID\n";
    // ID card: CID only (no HEADING to avoid plabel parse issues in R16.1)
    snprintf(buf, sizeof(buf), "$ %s\n%10d\n", title.c_str(), cid);
    out << buf;

    // Card 1: SSID MSID SSTYP=3 MSTYP=3 (10-char fields)
    snprintf(buf, sizeof(buf),
             "%10d%10d%10d%10d%10d%10d%10d%10d\n",
             slavePid, masterPid, 3, 3, 0, 0, 0, 0);
    out << buf;

    // Mandatory Card 2: FS FD DC VC VDC PENCHK BT DT
    out << "$#       fs        fd        dc        vc       vdc    penchk        bt        dt\n"
        << fldG(0.0) << fldG(0.0) << fldG(0.0) << fldG(0.0) << fldG(0.0)
        << iField(0) << fldG(0.0) << fldG(1.0e20) << "\n";

    // Mandatory Card 3: SFS SFM SST MST SFST SFMT FSF VSF — 실수 칸 여덟이라 실수꼴로 쓴다(2026-11-23 · 3차 7판 L-27). 예전 「1 1 0 0 1 1 1 1」
    //   은 값은 같지만 info 가 선택 카드 Card A 가 밀려 올라온 손상으로 의심했다(둘)
    out << "$#      sfs       sfm       sst       mst      sfst      sfmt       fsf       vsf\n";
    const std::string t = keepF(-std::ceil(1.1e4 * gap / 1.2) / 1.0e4, "%10.4f");   // 넷째 자리에서 올린다
    snprintf(buf, sizeof(buf), "%10.3f%10.3f%s%s%10.3f%10.3f%10.3f%10.3f\n", 1.0, 1.0, t.c_str(), t.c_str(), 1.0, 1.0, 1.0, 1.0);
    out << buf;
}

// ─────────────────────────────────────────────────────────────
// Main entry
// ─────────────────────────────────────────────────────────────

void writeContacts(std::ostream& out, const BatteryConfig& cfg,
                   int nUnitCells,
                   const std::vector<int>& cellPids) {
    writeComment(out, "Contacts (SOFT=1 · cell self-contact SOFT=2)");   // 예전 「SOFT=1」 은 자기 접촉(SOFT=2)과 어긋났다(L-17)

    double meshSize = batteryMeshSize(cfg.tier);
    double sofscl   = batterySofscl(meshSize,
                                    cfg.contact.sofscl_base,
                                    5.0,
                                    cfg.contact.sofscl_pow);

    // 1. Indenter → Cell (part 100 → part set 102)
    //    압입자를 짓지 않으면 쓰지 않는다 — bare · swell · no_impactor(2026-12-03 · B11 — 예전엔 mode 만 보아 no_impactor 덱에서
    //    없는 PART 100 을 가리켰다)
    if (batteryBuildsImpactor(cfg)) {
        writeA2S(out, CID_INDENT_TO_CELL, "Indenter_to_Cell",
                 PID_INDENTER,          // slave: indenter part
                 SID_PART_CELL,         // master: all cell parts (set)
                 3,                     // SSTYP=3 (part)
                 2,                     // MSTYP=2 (part set)
                 sofscl,
                 cfg.contact.sst_ext, cfg.contact.sst_ext, cfg.contact.depth);
    }

    // 2. Cell self-contact (part set 102)
    writeASS(out, CID_CELL_SELF, "Cell_Self_Contact",
             SID_PART_CELL, 2, sofscl, cfg.contact.sst_self, cfg.contact.depth);

    // 3. 파우치 ↔ 맨 바깥 집전체 — 층끼리는 절점을 나눠 묶을 것이 없다. 파우치의 중심면은 집전체에서 두께 절반 + 전해질 틈만큼 떨어져 있다
    //    (dome_cap 의 가운데도 같고 둘레는 더 가깝다)
    const double gap = cfg.thick.pouch / 2.0 + std::max(cfg.thick.buffer, 0.0);   // 0 이하면 전해질 층을 짓지 않는다
    const double gapTop = gap + (cfg.allShell ? cfg.thick.anode / 2.0 : 0.0);   // all_shell 의 Cu 는 음극의 중심면에 있다
    writeTied(out, CID_TIED_BASE,     "Pouch_Bot_to_Jelly", PID_POUCH_BOTTOM, bat_pid_stacked(0, LT_AL), gap);
    writeTied(out, CID_TIED_BASE + 1, "Pouch_Top_to_Jelly", PID_POUCH_TOP, bat_pid_stacked(nUnitCells - 1, LT_CU), gapTop);

    // 4. 바닥판 → 셀 — dent 의 받침. 압입자 접촉과 같은 값(2026-12-27 · 사용자 결정 — 예전엔 셀을 받치는 것이 없었다). side 는 파우치 둘레를
    //    고정한다(writeBoundaryCards). 접촉을 순번으로 가리키는 op 이 있어 맨 뒤에 둔다
    if (batteryBuildsImpactor(cfg) && cfg.mode == "dent")
        writeA2S(out, CID_GROUND_TO_CELL, "Ground_Plate_to_Cell", PID_GROUND, SID_PART_CELL, 3, 2, sofscl,
                 cfg.contact.sst_ext, cfg.contact.sst_ext, cfg.contact.depth);

    // 5. PCM 의 두 강체 파트는 가운데 절점을 나눠 쓴다 — 절점을 나누는 강체는 합쳐야 한다(Vol_I 10-169 · 2026-12-27 · 사용자 결정)
    if (!cfg.noPcm) {
        char buf[64];
        snprintf(buf, sizeof(buf), "%10d%10d%10d\n", PID_PCM_POS, PID_PCM_NEG, 0);
        out << "*CONSTRAINED_RIGID_BODIES\n$#    pidl      pidc     iflag\n" << buf;
    }

    (void)cellPids;
}

} // namespace bat
