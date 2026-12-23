#!/usr/bin/env python3
# load `select: tied` 가 접촉 · 세트를 정본으로 읽는지 재는 회귀 — _MPP · 파트 세트 · LONG · + · 콤마 · contact_id
"""
무엇이 문제였나(2026-12-22 · 적대적 검토 B5) — load 만 접촉 카드를 직접 10 칸씩 잘라 읽었다. `_MPP` 의 MPP 카드를 Card 1 로, LONG · `+` · 콤마 카드의
SURFA 를 0 으로 읽고, SURFATYP 2(파트 세트)의 번호를 세그먼트 세트로 찾았다. `contact_id` 를 주면 면 0 개인 `*SET_SEGMENT` 와 그것을 가리키는
`*LOAD_SEGMENT_SET` 을 rc 0 으로 냈다(하중 없는 덱). `contact_id` 의 CID 도 「몇째 *CONTACT 인가」 로만 읽었다.

규칙 — 접촉은 `ct_parseContacts`, 세트는 `ct_parseSets` · `ct_setMembers`(접촉 op 과 같은 정본). contact_id 는 ID 카드의 CID 가 먼저이고, 그 CID 가
없으면 덱에서 몇째 접촉인가다(예전 뜻). 파트 · 파트 세트 · 전체로 걸린 쪽은 그 파트의 겉면, 세그먼트 세트면 그 면. 하나도 못 고르면 rc 1 과
까닭이고 덱을 쓰지 않는다. tied 접촉이 아예 없을 때의 「경고 뒤 겉면」 은 그대로다.

★제 파트 쪽만(2026-12-23 · 사용자 결정) — 세그먼트 세트로 걸린 접촉은 두 세트의 면에 모두 하중을 걸어, 맞붙은 두 파트를 서로 반대로 눌렀다(압력 10 의 합
이 0). part 로 적은 파트의 면에만 건다(파트 번호로 만든 접촉은 전부터 그랬다). 두 세트에 그 파트의 면이 없으면 rc 1 이다.

  A. 접촉 꼴 넷(세그먼트 · _MPP · 파트 · 파트 세트) × 칸 꼴 일곱 × (자동 · contact_id) — 고른 면이 손으로 센 것과 같다
  B. contact_id — CID 가 먼저 · 없으면 차례 · 없는 번호 · tied 가 아닌 접촉 · 없는 세트는 rc 1
  C. 제목의 PID 번호는 전체가 맞아야 한다(PID1 과 PID10) · 접촉이 없으면 경고 뒤 겉면
  D. assemble — 같은 실행의 contact create 뒤 load
  F. 압력의 부호(2026-12-23) — 접촉의 세그먼트를 안쪽으로 감아 적은 덱에서도 압력 10 의 합이 -10 이다. 예전엔 감김을 그대로 옮겨 +10(당기는 쪽)이었다.
     셸은 감김을 그대로 둔다(어느 쪽이 바깥인지 정할 수 없다)
  E. 제 파트 쪽만 — 압력 · 힘의 합(Fz)을 산출에서 센다 · 반대 파트 · 같은 면은 한 번 · 절점을 나눠 쓰는 경계 · 요소 면이 아닌 세그먼트 · 파트의 면이 없으면 rc 1

usage: test_load_tied_select.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS = []
BIN = ""
FORMS = ("std", "i10", "long", "plus", "minus", "pct", "comma")
SUFFIX = {"plus": "+", "minus": "-", "pct": "%"}
PIDS = (1, 2, 10)
TOP1, BOT2 = (5, 6, 7, 8), (9, 10, 11, 12)      # 육면체 1 의 윗면 · 육면체 2 의 아랫면


def check(name, cond, detail=""):
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-700:]))
    return cond


def run(d, *args):
    p = subprocess.run([BIN] + list(args), cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    return p.returncode, p.stdout + p.stderr


def write(d, name, lines):
    with open(os.path.join(d, name), "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


class Form:
    """덱 한 벌의 칸 폭 — iw 정수 · rw 좌표 · cw 접촉 · 세트 카드 · gw 그 밖의 10 칸 카드"""

    def __init__(self, name):
        self.name = name
        lng = name in ("long", "minus")
        self.kw = "*KEYWORD LONG=Y" if lng else ("*KEYWORD I10=Y" if name == "i10" else "*KEYWORD")
        self.iw = 20 if lng else (10 if name == "i10" else 8)
        self.rw = 20 if lng else 16
        self.gw = 20 if lng else 10
        self.cw = 20 if name in ("long", "plus") else 10
        self.suf = SUFFIX.get(name, "")

    def card(self, *v):
        if self.name == "comma":
            return ",".join(str(x) for x in v)
        return "".join(str(x).rjust(self.cw) for x in v)

    def idcard(self, cid, title):
        return "%d,%s" % (cid, title) if self.name == "comma" else str(cid).rjust(self.cw) + title

    def g(self, *v):
        return "".join(str(x).rjust(self.gw) for x in v)

    def mesh(self):
        """1 × 1 × 1 육면체 셋을 z 로 쌓는다(파트 1 · 2 · 10 · 절점을 나눠 쓰지 않는다)"""
        L = [self.kw, "*NODE"]
        n = 0
        for b in range(3):
            for z in (0, 1):
                for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    n += 1
                    L.append(str(n).rjust(self.iw) + "".join(("%.6f" % v).rjust(self.rw) for v in (x, y, z + b)))
        L.append("*ELEMENT_SOLID")
        for b, p in enumerate(PIDS):
            L.append("".join(str(v).rjust(self.iw) for v in [b + 1, p] + [b * 8 + k for k in range(1, 9)]))
        for p in PIDS:
            L += ["*PART", "part%d" % p, self.g(p, 1, 1)]
        L += ["*SECTION_SOLID", self.g(1, 1), "*MAT_ELASTIC", self.g(1, "7.85E-9", "210000.", "0.3")]
        s = self.suf
        return L + ["*SET_SEGMENT_TITLE" + s, "faceA", self.card(41), self.card(*TOP1), "*SET_SEGMENT_TITLE" + s, "faceB", self.card(42), self.card(*BOT2),
                    "*SET_PART_LIST" + s, self.card(51), self.card(1), "*SET_PART_LIST" + s, self.card(52), self.card(2)]

    def contact(self, kind, cid, title="tie", typ="TIED_SURFACE_TO_SURFACE"):
        c1 = {"seg": (41, 42, 0, 0), "mpp": (41, 42, 0, 0), "part": (1, 2, 3, 3), "partset": (51, 52, 2, 2), "gone": (41, 99, 0, 0), "gone2": (98, 99, 0, 0)}[kind]
        L = ["*CONTACT_%s%s_ID%s" % (typ, "_MPP" if kind == "mpp" else "", self.suf), self.idcard(cid, title)]
        if kind == "mpp":
            L.append(self.card(0, 200, 0, 3))
        return L + [self.card(*c1), self.card("0.1"), self.card("1.0", "1.0")]


def surface(b):
    n = [b * 8 + k for k in range(1, 9)]
    return {tuple(sorted(n[i] for i in f)) for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))}


def loaded(path, w):
    """*LOAD_SEGMENT_SET 이 가리키는 *SET_SEGMENT 의 면(정렬한 절점) — 이 op 이 쓴 블록은 덱 폭의 고정 칸이다"""
    sets, loads, kw, rows = {}, [], None, []

    def close():
        if kw and kw.startswith("*SET_SEGMENT") and rows[0].startswith("Load_PID"):
            sets[int(rows[1][:w])] = rows[2:]
        if kw and kw.startswith("*LOAD_SEGMENT_SET"):
            loads.append(int(rows[0][:w]))

    for l in open(path, encoding="utf-8").read().split("\n"):
        if l[:1] == "*":
            close()
            kw, rows = l.strip().upper(), []
        elif l[:1] != "$" and l.strip():
            rows.append(l)
    close()
    out = []
    for s in loads:
        for l in sets.get(s, []):
            out.append(tuple(sorted(int(l[k * w:(k + 1) * w]) for k in range(4))))
    return out


def load(d, f, tail, cid=0, part=1):
    write(d, "m.k", f.mesh() + tail + ["*END"])
    write(d, "a.yaml", ["model: m.k", "output: o.k", "loads:", "  - part: %d" % part, "    mode: normal_pressure", "    value: 2.5", "    select: tied"] +
          (["    contact_id: %d" % cid] if cid else []))
    if os.path.exists(os.path.join(d, "o.k")):
        os.remove(os.path.join(d, "o.k"))
    rc, out = run(d, "load", "a.yaml")
    p = os.path.join(d, "o.k")
    return rc, (loaded(p, f.gw) if rc == 0 else None), out, os.path.exists(p)


def sec_a(d):
    print("[A 접촉 꼴 × 칸 꼴]")
    for kind in ("seg", "mpp", "part", "partset"):
        want = {TOP1} if kind in ("seg", "mpp") else surface(0)
        title = "AUTO_PID1_PID2" if kind in ("seg", "mpp") else "tie"
        for name in FORMS:
            f = Form(name)
            for cid in (0, 7):
                rc, got, out, _ = load(d, f, f.contact(kind, 7, title), cid)
                check("A %s · %s · contact_id %s — 면 %d" % (kind, name, cid or "없음", len(want)), rc == 0 and set(got) == want and len(got) == len(want) and
                      "[WARN]" not in out, (rc, got, out[-400:]))


def sec_b(d):
    print("[B contact_id]")
    f = Form("std")
    slide = f.contact("part", 2, "slide", "AUTOMATIC_SURFACE_TO_SURFACE")
    both = slide + f.contact("seg", 7) + f.contact("part", 1)
    rc, got, out, _ = load(d, f, both, 7)
    check("B CID 7(둘째 접촉) — 파트 1 의 세그먼트", rc == 0 and got == [TOP1], (rc, got, out[-300:]))
    rc, got, out, _ = load(d, f, both, 1)
    check("B CID 1(셋째 접촉)이 「첫째 접촉」 보다 먼저 — 파트 1 의 겉면", rc == 0 and set(got) == surface(0), (rc, got, out[-300:]))
    rc, got, out, _ = load(d, f, both, 3)
    check("B CID 3 이 없으면 셋째 접촉", rc == 0 and set(got) == surface(0), (rc, got, out[-300:]))
    rc, got, out, ex = load(d, f, both, 2)
    check("B tied 가 아닌 접촉(CID 2) — rc 1 · 출력 없음 · 까닭", rc == 1 and not ex and "tied 접촉이 아니다" in out, (rc, out[-300:]))
    rc, got, out, ex = load(d, f, both, 99)
    check("B 없는 번호 — rc 1 · 출력 없음 · 까닭", rc == 1 and not ex and "contact_id 99" in out, (rc, out[-300:]))
    rc, got, out, _ = load(d, f, f.contact("gone", 7), 7)
    check("B 한쪽 세트만 있으면 그쪽 면", rc == 0 and got == [TOP1], (rc, got, out[-300:]))
    for cid in (0, 7):
        rc, got, out, ex = load(d, f, f.contact("gone2", 7, "AUTO_PID1_PID2"), cid)
        check("B 두 세트가 다 없다(contact_id %s) — rc 1 · 세트 번호를 말한다" % (cid or "없음"), rc == 1 and not ex and "98" in out and "99" in out, (rc, got, out[-300:]))
    rc, got, out, ex = load(d, f, f.contact("part", 7), 7, 10)
    check("B 그 접촉에 없는 파트(10) — rc 1", rc == 1 and not ex and "파트 10" in out, (rc, got, out[-300:]))


    write(d, "b.yaml", ["model: m.k", "output: o2.k", "loads:", "  - part: 1", "    mode: force", "    value: 10", "    direction: [0, 0, 1]", "    select: set", "    set_id: 77"])
    rc, out = run(d, "load", "b.yaml")
    check("B select: set · force — 없는 세트 77 은 rc 1 · 세트 번호를 말한다", rc == 1 and "77" in out and not os.path.exists(os.path.join(d, "o2.k")), (rc, out[-300:]))
    for name in ("std", "long", "plus", "comma"):
        g = Form(name)
        write(d, "m.k", g.mesh() + ["*END"])
        write(d, "b.yaml", ["model: m.k", "output: o3.k", "loads:", "  - part: 1", "    mode: force", "    value: 10", "    direction: [0, 0, 1]", "    select: set", "    set_id: 41"])
        rc, out = run(d, "load", "b.yaml")
        check("B select: set · force · %s — 넓이 1 의 면 하나로 압력 10" % name, rc == 0 and "pressure=10 " in out, (rc, out[-300:]))


def sec_c(d):
    print("[C 제목의 PID · 접촉 없음]")
    f = Form("std")
    rc, got, out, _ = load(d, f, f.contact("seg", 7, "AUTO_PID10_PID2"))
    check("C 파트 1 은 PID10 에 걸리지 않는다 — 경고 뒤 겉면 6", rc == 0 and set(got) == surface(0) and "[WARN] [load] No tied contacts found" in out, (rc, got, out[-300:]))
    rc, got, out, ex = load(d, f, f.contact("seg", 7, "AUTO_PID10_PID2"), 0, 10)
    check("C 파트 10 은 PID10 에 걸리지만 두 세트에 그 파트의 면이 없다 — rc 1 · 출력 없음 · 두 세트를 말한다",
          rc == 1 and not ex and "세그먼트 세트 41 에 파트 10 의 면이 없다" in out and "세그먼트 세트 42 에 파트 10 의 면이 없다" in out, (rc, got, out[-300:]))
    rc, got, out, _ = load(d, f, [])
    check("C 접촉이 없다 — 경고 뒤 겉면 6(예전 그대로)", rc == 0 and set(got) == surface(0) and "[WARN] [load] No tied contacts found" in out, (rc, got, out[-300:]))


def sec_d(d):
    print("[D assemble — 같은 실행의 contact create]")
    for name in ("std", "long"):
        f = Form(name)
        write(d, "m.k", f.mesh() + ["*END"])
        write(d, "s.yaml", ["base_model: m.k", "output: s", "operations:", "  - type: contact", "    actions:", "      - action: create", "        contact_type: tied",
                            "        slave: { pid: 1 }", "        master: { pid: 2 }", "        title: NEW", "  - type: load", "    loads:", "      - part: 1",
                            "        mode: normal_pressure", "        value: 1.0", "        select: tied", "        contact_id: 1"])
        rc, out = run(d, "assemble", "s.yaml")
        got = loaded(os.path.join(d, "s.k"), f.gw) if rc == 0 else None
        check("D %s — 앞 op 이 만든 접촉의 면이 든다" % name, rc == 0 and got and "No tied contacts" not in out, (rc, got, out[-500:]))


def fz(path):
    """표준 칸 산출의 *LOAD_SEGMENT_SET 이 만드는 z 힘 — 압력은 법선(N1 → N4 오른손)의 반대로 민다. (면 수, Fz, SF)"""
    xyz, sets, loads, kw, rows = {}, {}, [], None, []

    def close():
        if kw == "*NODE":
            for r in rows:
                xyz[int(r[:8])] = [float(r[8 + 16 * k:24 + 16 * k]) for k in range(3)]
        elif kw and kw.startswith("*SET_SEGMENT") and rows[0].startswith("Load_PID"):
            sets[int(rows[1][:10])] = [[int(r[10 * k:10 * k + 10]) for k in range(4)] for r in rows[2:]]
        elif kw and kw.startswith("*LOAD_SEGMENT_SET"):
            loads.append((int(rows[0][:10]), float(rows[0][20:30])))

    for l in open(path, encoding="utf-8").read().split("\n"):
        if l[:1] == "*":
            close()
            kw, rows = l.strip().upper(), []
        elif l[:1] != "$" and l.strip():
            rows.append(l)
    close()
    n, total = 0, 0.0
    for s, sf in loads:
        for q in sets[s]:
            p = [xyz[i or q[2]] for i in q]
            a, b = [p[2][k] - p[0][k] for k in (0, 1)], [p[3][k] - p[1][k] for k in (0, 1)]
            total -= sf * (a[0] * b[1] - a[1] * b[0]) / 2
            n += 1
    return n, round(total, 6), loads[0][1] if loads else None


def sec_e(d):
    print("[E 제 파트 쪽만]")
    f = Form("std")
    out_up = ["*SET_SEGMENT", f.card(43), f.card(9, 12, 11, 10)]        # 육면체 2 의 아랫면을 바깥(-z)으로
    face = ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID", f.idcard(7, "AUTO_PID1_PID2"), f.card(41, 43, 0, 0), f.card("0.1"), f.card("1.0", "1.0")]

    def go(name, tail, body, part=1, mesh=None):
        write(d, "m.k", (mesh or f.mesh()) + tail + ["*END"])
        write(d, "a.yaml", ["model: m.k", "output: o.k", "loads:", "  - part: %d" % part, "    select: tied"] + ["    " + b for b in body])
        p = os.path.join(d, "o.k")
        if os.path.exists(p):
            os.remove(p)
        rc, out = run(d, "load", "a.yaml")
        return rc, (fz(p) if rc == 0 else None), out, os.path.exists(p)

    P10 = ["mode: normal_pressure", "value: 10.0"]
    rc, got, out, _ = go("n", out_up + face, P10)
    check("E 압력 10 · 파트 1 — 면 1 · 합 -10(전엔 면 2 · 합 0)", rc == 0 and got == (1, -10.0, 10.0), (rc, got, out[-300:]))
    rc, got, out, _ = go("n", out_up + face, P10, 2)
    check("E 압력 10 · 파트 2 — 면 1 · 합 +10", rc == 0 and got == (1, 10.0, 10.0), (rc, got, out[-300:]))
    rc, got, out, _ = go("n", out_up + face, ["mode: pressure", "value: 10.0", "direction: [0, 0, 1]"])
    check("E 압력 10 · direction +z · 파트 1 — 면 1 · 합 -10", rc == 0 and got == (1, -10.0, 10.0), (rc, got, out[-300:]))
    wide = ["*SET_SEGMENT", f.card(46), f.card(9, 12, 11, 10), f.card(9, 10, 14, 13), "*CONTACT_TIED_SURFACE_TO_SURFACE_ID", f.idcard(7, "AUTO_PID1_PID2"),
            f.card(41, 46, 0, 0), f.card("0.1"), f.card("1.0", "1.0")]      # 파트 2 쪽 세트에 옆면(-y)도 있다
    rc, got, out, ex = go("n", wide, ["mode: pressure", "value: 10.0", "direction: [0, -1, 0]"])
    check("E direction 에 맞는 면이 파트 2 쪽에만 있다 — rc 1 · 까닭 · 출력 없음(전엔 파트 2 의 옆면에 걸었다)",
          rc == 1 and not ex and "다른 파트 쪽에만 있다(파트 1 쪽 면 1 개는 맞지 않는다)" in out, (rc, got, out[-300:]))
    rc, got, out, _ = go("n", out_up + face, ["mode: force", "value: 10.0", "direction: [0, 0, 1]"])
    check("E 힘 10 — 제 면 하나로 나눠 SF 10(전엔 두 면이라 5)", rc == 0 and got == (1, -10.0, 10.0), (rc, got, out[-300:]))
    rc, got, out, _ = go("n", out_up + face + ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID", f.idcard(8, "AUTO_PID1_PID10"), f.card(41, 43, 0, 0), f.card("0.1"), f.card("1.0", "1.0")], P10)
    check("E 두 접촉이 같은 면을 든다 — 한 번만(합 -10)", rc == 0 and got == (1, -10.0, 10.0), (rc, got, out[-300:]))
    # 절점을 나눠 쓰는 두 육면체 — 경계의 면은 두 파트의 면이고 두 세트가 같은 면을 든다
    m = [l.replace("%8d%8d%8d%8d%8d%8d" % (2, 2, 9, 10, 11, 12), "%8d%8d%8d%8d%8d%8d" % (2, 2, 5, 6, 7, 8)) for l in f.mesh()]
    m = [f.card(5, 8, 7, 6) if l == f.card(*BOT2) else l for l in m]
    seg = ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID", f.idcard(7, "AUTO_PID1_PID2"), f.card(41, 42, 0, 0), f.card("0.1"), f.card("1.0", "1.0")]
    rc, got, out, _ = go("n", seg, P10, mesh=m)
    check("E 절점을 나눠 쓰는 경계 — 같은 면은 한 번(합 -10)", rc == 0 and got == (1, -10.0, 10.0), (rc, got, out[-300:]))
    # 요소의 면을 세모 둘로 나눠 적은 세트 — 요소 면은 아니지만 절점이 모두 파트 1 의 것이다
    tri = ["*SET_SEGMENT", f.card(44), f.card(5, 6, 7, 7), f.card(5, 7, 8, 8), "*CONTACT_TIED_SURFACE_TO_SURFACE_ID", f.idcard(7, "AUTO_PID1_PID2"), f.card(44, 43, 0, 0), f.card("0.1"), f.card("1.0", "1.0")]
    rc, got, out, _ = go("n", out_up + tri, P10)
    check("E 세모 둘로 나눠 적은 세트 — 절점이 제 파트의 것이면 든다(면 2 · 합 -10)", rc == 0 and got == (2, -10.0, 10.0), (rc, got, out[-300:]))
    tri2 = ["*SET_SEGMENT", f.card(47), f.card(9, 11, 10, 10), f.card(9, 12, 11, 11), "*CONTACT_TIED_SURFACE_TO_SURFACE_ID", f.idcard(7, "AUTO_PID1_PID2"), f.card(41, 47, 0, 0), f.card("0.1"), f.card("1.0", "1.0")]
    rc, got, out, _ = go("n", tri2, P10)
    check("E 상대 파트의 면을 세모 둘로 나눠 적은 세트 — 고르지 않는다(면 1 · 합 -10)", rc == 0 and got == (1, -10.0, 10.0), (rc, got, out[-300:]))
    # 얇은 파트 2 가 파트 1 사이에 절점을 나눠 끼었다 — 파트 2 의 옆면은 절점이 모두 파트 1 의 것이지만 파트 1 의 면이 아니다
    slab = [l.replace("%8d%8d%8d%8d%8d%8d" % (2, 2, 9, 10, 11, 12), "%8d%8d%8d%8d%8d%8d" % (2, 2, 5, 6, 7, 8)) for l in f.mesh()]
    slab = [l.replace("%8d%8d%8d%8d%8d%8d" % (3, 10, 17, 18, 19, 20), "%8d%8d%8d%8d%8d%8d" % (3, 1, 13, 14, 15, 16)) for l in slab]
    side = ["*SET_SEGMENT", f.card(45), f.card(5, 6, 14, 13), "*CONTACT_TIED_SURFACE_TO_SURFACE_ID", f.idcard(7, "AUTO_PID1_PID2"), f.card(45, 45, 0, 0), f.card("0.1"), f.card("1.0", "1.0")]
    rc, got, out, ex = go("n", side, P10, mesh=slab)
    check("E 다른 파트의 옆면은 절점이 다 제 것이어도 고르지 않는다 — rc 1", rc == 1 and not ex and "세그먼트 세트 45 에 파트 1 의 면이 없다" in out, (rc, got, out[-300:]))


def sec_f(d):
    print("[F 압력의 부호 — 바깥 법선]")
    f = Form("std")
    IN1, OUT1 = (5, 8, 7, 6), (5, 6, 7, 8)                              # 육면체 1 의 윗면을 안쪽 · 바깥으로 감은 것

    def go(faces, body, part=1, other=((9, 12, 11, 10),), mesh=None, op="load"):
        tail = ["*SET_SEGMENT", f.card(61)] + [f.card(*q) for q in faces] + ["*SET_SEGMENT", f.card(62)] + [f.card(*q) for q in other]
        tail += ["*CONTACT_TIED_SURFACE_TO_SURFACE_ID", f.idcard(7, "AUTO_PID1_PID2"), f.card(61, 62, 0, 0), f.card("0.1"), f.card("1.0", "1.0")]
        write(d, "m.k", (mesh or f.mesh()) + tail + ["*END"])
        key = {"load": "loads", "boundary": "boundaries", "rbe": "rbe"}[op]
        write(d, "a.yaml", ["model: m.k", "output: o.k", key + ":", "  - part: %d" % part] + ["    " + b for b in body])
        p = os.path.join(d, "o.k")
        if os.path.exists(p):
            os.remove(p)
        rc, out = run(d, op, "a.yaml")
        txt = open(p, encoding="utf-8").read() if os.path.exists(p) else None
        return rc, (fz(p) if rc == 0 and op == "load" else None), out, txt

    P10 = ["select: tied", "mode: normal_pressure", "value: 10.0"]
    for name, body in (("방향 없이", P10), ("direction +z", ["select: tied", "mode: pressure", "value: 10.0", "direction: [0, 0, 1]"]),
                       ("총 힘 10", ["select: tied", "mode: force", "value: 10.0", "direction: [0, 0, 1]"])):
        rc, got, out, t = go([IN1], body)
        rc2, got2, out2, t2 = go([OUT1], body)
        check("F 안쪽으로 감은 세그먼트 · %s — 합 -10(전엔 +10)" % name, rc == 0 and got == (1, -10.0, 10.0), (rc, got, out[-300:]))
        check("F 바깥으로 감은 세그먼트 · %s — 합 -10 · 카드 그대로" % name, rc2 == 0 and got2 == (1, -10.0, 10.0) and t2.count(f.card(*OUT1)) == 3, (rc2, got2, out2[-300:]))
        check("F 두 덱의 하중 세트 · %s — 같은 카드" % name, rc == rc2 == 0 and t.split("Load_PID")[1] == t2.split("Load_PID")[1], (rc, rc2))
    rc, got, out, _ = go([IN1], P10, 2, [(9, 10, 11, 12)])
    check("F 파트 2 의 아랫면(안쪽으로 감았다) — 합 +10", rc == 0 and got == (1, 10.0, 10.0), (rc, got, out[-300:]))
    rc, got, out, _ = go([(5, 6, 7, 7), (5, 8, 7, 7)], P10)
    check("F 세모 둘 가운데 하나만 거꾸로 — 면 2 · 합 -10(전엔 0)", rc == 0 and got == (2, -10.0, 10.0), (rc, got, out[-300:]))
    rc, got, out, t = go([(5, 7, 6, 0), (5, 8, 7, 0)], P10)
    zero = [l for l in t.split("Load_PID")[1].split("\n") if l[:1] == " "][1:3] if t else []
    check("F 넷째 칸이 0 인 세모 둘을 거꾸로 — 면 2 · 합 -10 · 넷째 칸은 0 그대로", rc == 0 and got == (2, -10.0, 10.0) and
          zero == [f.card(5, 6, 7, 0), f.card(5, 7, 8, 0)], (rc, got, zero, out[-300:]))
    # 음의 야코비안(절점 차례가 뒤집힌) 육면체 — 바깥은 요소 중심에서 먼 쪽이다
    flip = [l.replace("".join("%8d" % n for n in range(1, 9)), "".join("%8d" % n for n in (5, 6, 7, 8, 1, 2, 3, 4))) for l in f.mesh()]
    rc, got, out, _ = go([IN1], P10, mesh=flip)
    check("F 절점 차례가 뒤집힌 육면체 — 합 -10", rc == 0 and got == (1, -10.0, 10.0), (rc, got, out[-300:]))
    # 셸 — 어느 쪽으로 감았든 적힌 그대로
    sh = f.mesh()
    at = sh.index("*PART")
    shell = sh[:at] + ["*ELEMENT_SHELL", "".join("%8d" % v for v in (90, 20, 21, 22, 23, 24)), "*PART", "shell", f.g(20, 20, 1), "*SECTION_SHELL", f.g(20, 2), f.g("0.1", "0.1", "0.1", "0.1")] + sh[at:]
    shell = [l.replace("AUTO_PID1_", "AUTO_PID20_") for l in shell]
    for q, want in (((21, 22, 23, 24), -10.0), ((21, 24, 23, 22), 10.0)):
        tail = ["*SET_SEGMENT", f.card(63), f.card(*q), "*CONTACT_TIED_SURFACE_TO_SURFACE_ID", f.idcard(7, "AUTO_PID20_PID2"), f.card(63, 42, 0, 0), f.card("0.1"), f.card("1.0", "1.0")]
        write(d, "m.k", shell + tail + ["*END"])
        write(d, "a.yaml", ["model: m.k", "output: o.k", "loads:", "  - part: 20"] + ["    " + b for b in P10])
        rc, out = run(d, "load", "a.yaml")
        check("F 셸 면은 적힌 감김 그대로(합 %+g)" % want, rc == 0 and fz(os.path.join(d, "o.k")) == (1, want, 10.0), (rc, out[-300:]))
    # 안쪽 면 — 제 파트의 요소가 양쪽에 있으면 바깥이 없다. 적힌 그대로
    two = [l.replace("%8d%8d%8d%8d%8d%8d" % (2, 2, 9, 10, 11, 12), "%8d%8d%8d%8d%8d%8d" % (2, 1, 5, 6, 7, 8)) for l in f.mesh()]
    for q, want in ((OUT1, -10.0), (IN1, 10.0)):
        rc, got, out, _ = go([q], P10, mesh=two)
        check("F 제 파트의 요소가 양쪽에 있는 면은 적힌 감김 그대로(합 %+g)" % want, rc == 0 and got == (1, want, 10.0), (rc, got, out[-300:]))
    # 요소가 주 덱과 인클루드에 나뉜 파트 — 그 면의 요소가 인클루드에 있어도 바깥을 안다
    part = f.mesh()
    at = part.index("*ELEMENT_SOLID") + 1
    write(d, "i.k", ["*KEYWORD", "*ELEMENT_SOLID", part[at], "*END"])
    part[at] = "".join("%8d" % v for v in (9, 1, 17, 18, 19, 20, 21, 22, 23, 24))
    rc, got, out, _ = go([IN1], P10, mesh=part + ["*INCLUDE", "i.k"])
    check("F 그 면의 요소가 인클루드에 있는 파트 — 합 -10", rc == 0 and got == (1, -10.0, 10.0) and "나뉘어 있어" in out, (rc, got, out[-300:]))
    # assemble — 같은 실행의 contact create 가 낸 세그먼트
    write(d, "m.k", f.mesh() + ["*END"])
    for part, want in ((1, -10.0), (2, 10.0)):
        write(d, "s.yaml", ["base_model: m.k", "output: s", "operations:", "  - type: contact", "    actions:", "      - action: create", "        contact_type: tied", "        mode: segment",
                            "        slave: { pid: 1 }", "        master: { pid: 2 }", "        title: AUTO_PID1_PID2", "  - type: load", "    loads:", "      - part: %d" % part,
                            "        mode: pressure", "        value: 10.0", "        direction: [0, 0, %d]" % (1 if part == 1 else -1), "        select: tied"])
        rc, out = run(d, "assemble", "s.yaml")
        got = fz(os.path.join(d, "s.k")) if rc == 0 else None
        check("F assemble — contact 뒤 load · 파트 %d — 합 %+g" % (part, want), rc == 0 and got and got[1] == want, (rc, got, out[-400:]))
    # 부호가 없는 op — select: tied 를 받지 않는다
    for op, extra in (("boundary", ["dof: fixed"]), ("rbe", ["type: rbe2", "mode: spider"])):
        rc, _, out, t = go([IN1], ["select: tied"] + extra, op=op)
        check("F %s 의 select 에는 tied 가 없다 — rc 1 · 출력 없음" % op, rc == 1 and t is None and "tied" in out, (rc, out[-300:]))


def main():
    global BIN
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    BIN = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="ldtied_")
    try:
        for s in (sec_a, sec_b, sec_c, sec_d, sec_e, sec_f):
            s(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if FAILS:
        print("\nFAIL %d" % len(FAILS))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("\nALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
