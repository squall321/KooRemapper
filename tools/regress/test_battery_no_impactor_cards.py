#!/usr/bin/env python3
# battery 덱이 짓지 않은 몸(압입자 · 바닥판 · 강체)의 PART · SECTION · MAT 카드와 그 번호를 가리키는 접촉 · 세트를 쓰지 않는지 보는 회귀 시험
"""battery no_impactor 의 빈 카드 (2026-12-03 · B11 — 미룬 결함 3차 7판 「새로 본 것」).

왜 이 시험이 있나.

  적층(stacked) no_impactor: true(dent · side) 덱이 요소 없는 Impactor(PID 100) · Ground_Plate(PID 101) PART 카드를 썼고,
  압입자 접촉 Indenter_to_Cell 이 그 PID 100 을 SSTYP 3 으로 가리켰다(rc 0 · `info --strict` 도 PART 카드가 있어 통과했다).
  PART 카드는 mode 만 보았고(bare · swell 이 아니면 쓴다) 접촉도 mode 만 보았다. 강체를 하나도 짓지 않는 덱(no_pcm + no_impactor ·
  bare · swell · no_fixture)은 그 몸만 쓰는 강체 섹션(SECID 11) · 재질(MID 7 *MAT_RIGID)도 실었다 — 적층 · 권취 모두.
  이제 지은 몸만 PART 를 쓰고(적층 — 파트 세트가 비면 쓰지 않는다 · 권취는 전부터 그랬다), 압입자 접촉은 압입자를 지을 때만,
  강체 섹션 · 재질은 강체(압입자 · 바닥판 · PCM)를 하나라도 지을 때만 쓴다.

무엇을 보나(적층 · 권취 × mode dent · side · bare · swell × no_pcm false · true · 모두 no_impactor: true —
  bare · swell 은 no_fixture 를 거쳐 늘 압입자가 없다 · 대조로 dent · side 의 압입자 있는 덱 · phase_modes [swell, dent] + no_impactor)
  · rc 0 · `info --strict` rc 0 · 참조 무결성 OK
  · ★모든 *PART 카드의 PID 에 요소가 있다(빈 PART 없음)
  · ★접촉(SSTYP · MSTYP 3)과 *SET_PART_LIST 가 가리키는 PID 는 모두 요소가 있다 — no_impactor 면 PID 100 · 101 을 아무도 가리키지 않는다
  · ★강체 섹션(SECID 11) · 강체 재질(MID 7)은 그것을 쓰는 PART 가 있을 때만 있다
  · ★안 쓰는 카드 둘을 뺐다(2026-12-03 사용자 결정 「둘 다 뺀다」) — 옛 강체 셸 섹션 SECID 50(어느 PART 도 안 가리켰다)은 어느 덱에도
    없다 · 곡선 9901 은 가리키는 카드(압입자 처방 운동 · bare 의 세그먼트 하중)가 있을 때만 있다 — 예전엔 no_impactor dent · side 덱이
    아무도 안 가리키는 Indenter_Displacement 9901 을 실었다
  · 대조 — 압입자를 지으면 PART 100 · 101 에 요소가 있고 압입자 접촉이 있으며 MID 7 · SECID 11 이 있다

usage: test_battery_no_impactor_cards.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
IMP = {100, 101}   # 압입자 · 바닥판 PID(적층 · 권취 같다 — BatteryIds.h)
SEC_RIGID, MID_RIGID = 11, 7


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def fld(line, k):
    return line[10 * k:10 * k + 10].strip()


def read_deck(path):
    """PART 카드 {PID: (SECID, MID)} · 요소가 있는 PID · 정의된 SECID · MID · 접촉 [(이름, ssid, msid, sstyp, mstyp)] · 파트 세트 {SID: PID들}."""
    blocks, cur = [], None
    for raw in open(path, encoding="utf-8", errors="replace"):
        l = raw.rstrip("\n")
        if l.startswith("*"):
            cur = (l.split()[0].upper(), [])
            blocks.append(cur)
        elif cur is not None and not l.startswith("$"):
            cur[1].append(l)
    parts, elem_pids, secids, mids, contacts, psets = {}, set(), set(), set(), [], {}
    curves, curve_refs = set(), set()   # *DEFINE_CURVE 의 LCID · 처방 운동(LCID 칸 3) · 세그먼트 하중(칸 1)이 가리키는 LCID
    for kw, data in blocks:
        if kw.startswith("*DEFINE_CURVE"):
            curves.add(int(fld(data[1 if kw.endswith("_TITLE") else 0], 0)))
        elif kw.startswith("*BOUNDARY_PRESCRIBED_MOTION"):
            curve_refs |= {int(fld(l, 3)) for l in data if l.strip() and fld(l, 3)}
        elif kw == "*LOAD_SEGMENT_SET":
            curve_refs |= {int(fld(l, 1)) for l in data if l.strip() and fld(l, 1)}
        title = 1 if kw.endswith("_TITLE") else 0
        if kw == "*PART":
            c = data[1]
            parts[int(fld(c, 0))] = (int(fld(c, 1)), int(fld(c, 2)))
        elif kw.startswith("*ELEMENT_"):
            for l in data:
                if l.strip():
                    elem_pids.add(int(l[8:16]))
        elif kw.startswith("*SECTION_"):
            secids.add(int(fld(data[title], 0)))
        elif kw.startswith("*MAT_") and not kw.startswith("*MAT_ADD") and not kw.startswith("*MAT_THERMAL"):
            mids.add(int(fld(data[title], 0)))
        elif kw.startswith("*CONTACT_"):
            c1 = data[1 if kw.endswith("_ID") else 0]
            contacts.append((kw, int(fld(c1, 0)), int(fld(c1, 1) or 0), int(fld(c1, 2) or 0), int(fld(c1, 3) or 0)))
        elif kw.startswith("*SET_PART_LIST"):
            sid = int(fld(data[title], 0))
            psets[sid] = {int(fld(l, k)) for l in data[title + 1:] for k in range(8) if fld(l, k) and int(fld(l, k)) > 0}
    read_deck.curves, read_deck.curve_refs = curves, curve_refs
    return parts, elem_pids, secids, mids, contacts, psets


def referenced_pids(contacts, psets):
    refs = set()
    for _kw, ssid, msid, sstyp, mstyp in contacts:
        if sstyp == 3:
            refs.add(ssid)
        if mstyp == 3 and msid > 0:
            refs.add(msid)
    for pids in psets.values():
        refs |= pids
    return refs


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="bnoimp_")

    def gen(tag, text):
        d = os.path.join(root, tag)
        os.makedirs(d)
        with open(os.path.join(d, "b.yaml"), "w", encoding="utf-8") as f:
            f.write(text)
        p = subprocess.run([binary, "battery", "b.yaml"], cwd=d, capture_output=True, text=True, timeout=900,
                           encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr, sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".k"))

    def strict(k):
        q = subprocess.run([binary, "info", k, "--strict"], capture_output=True, text=True, timeout=900,
                           encoding="utf-8", errors="replace")
        qo = q.stdout + q.stderr
        return q.returncode == 0 and "참조 무결성 OK" in qo, [l.strip() for l in qo.splitlines() if "정의되지 않" in l][:3]

    def judge(label, k, impactor):
        parts, elem_pids, secids, mids, contacts, psets = read_deck(k)
        ok, bad = strict(k)
        check("%s → info --strict rc 0 · 참조 무결성 OK" % label, ok, bad)
        empty = sorted(p for p in parts if p not in elem_pids)
        check("★%s — 모든 *PART 카드의 PID 에 요소가 있다(빈 PART 없음)" % label, not empty, empty)
        dangling = sorted(referenced_pids(contacts, psets) - elem_pids)
        check("★%s — 접촉(SSTYP · MSTYP 3) · *SET_PART_LIST 가 가리키는 PID 에 모두 요소가 있다" % label, not dangling,
              (dangling, [c for c in contacts if c[1] in dangling or c[2] in dangling]))
        uses_sec = any(s == SEC_RIGID for s, _m in parts.values())
        uses_mid = any(m == MID_RIGID for _s, m in parts.values())
        check("★%s — 강체 섹션 SECID 11 · 재질 MID 7 은 쓰는 PART 가 있을 때만 있다" % label,
              (SEC_RIGID in secids) == uses_sec and (MID_RIGID in mids) == uses_mid,
              ("sec11", SEC_RIGID in secids, uses_sec, "mid7", MID_RIGID in mids, uses_mid))
        # 안 쓰는 카드 둘(2026-12-03 사용자 결정 「둘 다 뺀다」) — 옛 강체 셸 섹션 SECID 50 · 압입자 변위 곡선 9901
        check("★%s — 옛 강체 셸 섹션 SECID 50 이 없다 · 그것을 가리키는 PART 도 없다" % label,
              50 not in secids and not any(sc == 50 for sc, _m in parts.values()), sorted(secids))
        curves, refs = read_deck.curves, read_deck.curve_refs
        check("★%s — 곡선 9901 은 가리키는 카드(처방 운동 · 세그먼트 하중)가 있을 때만 있다 · 가리키면 있다" % label,
              (9901 in curves) == (9901 in refs), (sorted(curves), sorted(refs)))
        if impactor:
            check("%s — 대조: 압입자 · 바닥판 PART 100 · 101 에 요소 · 압입자 접촉이 PID 100 이나 그 세트를 가리킨다 · MID 7 있음" % label,
                  IMP <= set(parts) and IMP <= elem_pids and MID_RIGID in mids and
                  any(c[1] == 100 or (c[3] == 2 and 100 in psets.get(c[1], ())) for c in contacts),
                  (sorted(set(parts) & IMP), sorted(elem_pids & IMP), contacts[:2]))
        else:
            check("★%s — PID 100 · 101 이 PART 카드 · 접촉 · 파트 세트 어디에도 없다" % label,
                  not (set(parts) & IMP) and not (referenced_pids(contacts, psets) & IMP), sorted(set(parts) & IMP))

    try:
        for mt in ("stacked", "wound"):
            for mode in ("dent", "side", "bare", "swell"):
                for no_pcm in ("false", "true"):
                    label = "%s · %s · no_pcm %s · no_impactor" % (mt, mode, no_pcm)
                    rc, out, ks = gen("%s_%s_%s" % (mt, mode, no_pcm),
                                      "output: bt\nmodel_type: %s\ntier: -1\nmode: %s\nno_pcm: %s\nno_impactor: true\n"
                                      % (mt, mode, no_pcm))
                    if check("%s → rc 0 · 덱 하나" % label, rc == 0 and len(ks) == 1, (rc, ks, out[-300:])):
                        judge(label, ks[0], impactor=False)
            for mode in ("dent", "side"):
                label = "%s · %s · 압입자 있음(대조)" % (mt, mode)
                rc, out, ks = gen("%s_%s_imp" % (mt, mode), "output: bt\nmodel_type: %s\ntier: -1\nmode: %s\nno_pcm: true\n" % (mt, mode))
                if check("%s → rc 0 · 덱 하나" % label, rc == 0 and len(ks) == 1, (rc, ks, out[-300:])):
                    judge(label, ks[0], impactor=True)
            label = "%s · phase_modes [swell, dent] + no_impactor" % mt
            rc, out, ks = gen("%s_batch" % mt, "output: bt\nmodel_type: %s\ntier: -1\nmode: dent\nno_impactor: true\nbatch:\n"
                              "  phases: [1, 2]\n  phase_modes: [swell, dent]\n" % mt)
            if check("%s → rc 0 · 덱 둘" % label, rc == 0 and len(ks) == 2, (rc, ks, out[-300:])):
                for k in ks:
                    judge("%s · %s" % (label, os.path.basename(k)), k, impactor=False)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL — %d 항 실패 / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
