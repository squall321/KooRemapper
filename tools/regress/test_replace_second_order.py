#!/usr/bin/env python3
# assemble 의 replace 가 2차 솔리드(10 절점 사면체 · 20 절점 육면체) 앞에서 까닭과 고치는 길을 말하는지 재는 회귀 시험
"""replace 와 2차 솔리드 (2026-12-23).

무엇이 문제였나.

  replace 는 상세 메시를 1차 요소(코너 절점)로만 넣는다.
    대상 파트의 섹션이 2차 ELFORM(16 · 17 · 23 …)이면 그 카드 두 줄이 한 요소로 읽힌다. 왕복 검증이 막아 덱은 안 나갔지만 글이 「기대 6, 출력 덱 3」
      뿐이라 까닭도 고치는 길도 없었다.
    상세 메시가 2차 솔리드면 중간절점이 어느 요소도 쓰지 않는 절점으로 남았고 아무 말이 없었다(rc 0).

무엇을 보나.
  A. 대상이 2차 ELFORM — rc 1 · 파일 없음 · 글이 섹션의 ELFORM · 더한 요소 수 · 고치는 단계(elform 과 target_elform 값)를 말한다
  B. 그 글대로 elform 단계를 더하면 — 앞에 두든 뒤에 두든 — rc 0 이고 섹션 ELFORM · 요소 수가 맞다
  C. 상세 메시가 2차 솔리드 — [WARN] 의 두 수(요소 · 남는 중간절점)가 산출에서 잰 수와 같고, 산출의 요소는 코너만 쓴다. 글대로 cleanup-nodes 를
     돌리면 남는 절점이 0 이다
  D. 1차 대상 · 1차 상세 메시에는 그 글이 하나도 없다
  E. 파트 둘을 함께 갈아 끼워 하나만 2차면 — 옆 파트의 줄까지 먹혀 수가 어긋나도 — 까닭은 2차 파트만 말한다
  F. 덱의 섹션은 1차인데 같은 실행의 앞 elform 이 23 으로 바꿨으면, 바뀐 ELFORM 으로 까닭을 말한다
  G. 상세 메시의 번호가 띄엄띄엄하면 — 뒤 replace 가 앞 replace 가 낸 절점 · 요소 번호를 다시 내지 않는다(예전엔 개수만큼만 올려 같은 번호를 두 번 냈다 · rc 0)
  H. 상세 메시에 그 파트의 *SECTION_SOLID 가 없어도 10 · 20 · 27 절점 카드는 카드의 줄 수로 읽어 섹션이 있는 것과 같은 산출이다(20 · 27 은 2026-12-26 — 그 전엔 rc 1).
     여덟 절점 카드(두 줄 · 한 줄) · 섹션이 있는 덱은 그대로다
  I. 코너 차례를 모르는 2차 솔리드(15 · 21 · 40 절점 — ELFORM 26 · 25 · 28)의 상세 메시는 섹션이 있든 없든 rc 1 · 까닭(예전엔 섹션이 있으면 앞 여덟 칸을 코너로 넣었다 · rc 0)

usage: test_replace_second_order.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

BIN = ""
FAILS = []
NX = 3
# 육면체 하나를 여섯 사면체로(Freudenthal — 이웃 육면체와 면이 맞는다)
SIX = ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6))
TET_MID = ((0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3))
HEX_MID = ((0, 1), (1, 2), (2, 3), (3, 0), (0, 4), (1, 5), (2, 6), (3, 7), (4, 5), (5, 6), (6, 7), (7, 4))


def check(name, cond, detail=""):
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-900:]))
    return cond


def mesh(kind):
    """길이 NX × 1 × 1 상자. kind — hex · hex20 · tet · tet10. (절점 dict, 요소 목록)"""
    def nid(i, j, k):
        return 1 + i + (NX + 1) * (j + 2 * k)
    nodes = {nid(i, j, k): (float(i), float(j), float(k)) for k in range(2) for j in range(2) for i in range(NX + 1)}
    hexes = [[nid(i, 0, 0), nid(i + 1, 0, 0), nid(i + 1, 1, 0), nid(i, 1, 0), nid(i, 0, 1), nid(i + 1, 0, 1), nid(i + 1, 1, 1), nid(i, 1, 1)]
             for i in range(NX)]
    elems = [[h[a] for a in t] for h in hexes for t in SIX] if kind.startswith("tet") else hexes
    mids = {"tet10": TET_MID, "hex20": HEX_MID}.get(kind, ())
    seen = {}
    for e in elems:
        for a, b in mids:
            key = tuple(sorted((e[a], e[b])))
            if key not in seen:
                seen[key] = max(nodes) + 1
                nodes[seen[key]] = tuple((p + q) / 2.0 for p, q in zip(nodes[e[a]], nodes[e[b]]))
        corners = list(e)
        e.extend(seen[tuple(sorted((corners[a], corners[b])))] for a, b in mids)
    return nodes, elems


def deck(kind, elform):
    nodes, elems = mesh(kind)
    out = ["*KEYWORD", "*PART", "box", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, elform), "*MAT_ELASTIC",
           "%10d%10s%10s%10s" % (1, "7.85e-09", "210000.0", "0.3"), "*NODE"]
    out += ["%8d%16.8f%16.8f%16.8f" % ((n,) + nodes[n]) for n in sorted(nodes)]
    out.append("*ELEMENT_SOLID")
    for i, e in enumerate(elems):
        if len(e) > 8:
            out.append("%8d%8d" % (i + 1, 1))
            out += ["".join("%8d" % n for n in e[k:k + 10]) for k in range(0, len(e), 10)]
        else:
            c = e if len(e) == 8 else [e[0], e[1], e[2], e[3], e[3], e[3], e[3], e[3]]
            out.append("%8d%8d" % (i + 1, 1) + "".join("%8d" % n for n in c))
    return "\n".join(out + ["*END"]) + "\n"


def run(d, *args):
    p = subprocess.run([BIN] + list(args), cwd=d, capture_output=True, text=True, errors="replace", timeout=300)
    return p.returncode, p.stdout + p.stderr


def assemble(d, base, detail, before=(), after=()):
    """replace 하나(앞뒤로 단계를 더한다). (rc, 글, 산출 글 또는 None)"""
    ops = [("replace", {"target_pid": 1, "detail_flat": detail, "simple_bent": "bent.k"})]
    ops = [("elform", dict(target_pid=1, target_elform=v)) for v in before] + ops + [("elform", dict(target_pid=1, target_elform=v)) for v in after]
    out = os.path.join(d, "out.k")
    if os.path.exists(out):
        os.remove(out)
    with open(os.path.join(d, "a.yaml"), "w") as f:
        f.write("base_model: %s\noutput: out\noperations:\n" % base)
        for t, keys in ops:
            f.write("  - type: %s\n" % t + "".join("    %s: %s\n" % kv for kv in keys.items()))
    rc, log = run(d, "assemble", "a.yaml")
    return rc, log, open(out).read() if os.path.exists(out) else None


def read(text):
    """산출의 (절점 번호 집합, 요소 절점 목록, *SECTION_SOLID 의 ELFORM)"""
    nodes, elems, ef, mode = set(), [], None, ""
    for l in text.split("\n"):
        if l.startswith("*"):
            mode = l.strip().upper()
            continue
        if not l.strip() or l.startswith("$"):
            continue
        if mode == "*NODE":
            nodes.add(int(l[:8]))
        elif mode == "*ELEMENT_SOLID":
            elems.append([int(l[k:k + 8]) for k in range(16, len(l.rstrip()), 8)])
        elif mode == "*SECTION_SOLID" and ef is None:
            ef = int(l[10:20])
    return nodes, elems, ef


def part_a_b(d):
    print("\n[A · B] 대상 파트의 섹션이 2차 ELFORM")
    for base, ef, n in (("tet10", 17, 10), ("tet10", 16, 10), ("hex20", 23, 20)):
        with open(os.path.join(d, "base.k"), "w") as f:
            f.write(deck(base, ef))
        for detail, count, to in (("hex", NX, 1), ("tet", 6 * NX, 10)):
            tag = "%s(ELFORM %d) ← %s" % (base, ef, detail)
            rc, log, out = assemble(d, "base.k", detail + ".k")
            check(tag + " : rc 1 · 파일 없음", rc == 1 and out is None, log)
            err = " ".join(l for l in log.split("\n") if "[ERROR]" in l)
            check(tag + " : 글이 섹션의 ELFORM %d(%d 절점)과 더한 요소 %d 개를 말한다" % (ef, n, count),
                  "ELFORM %d(%d 절점)" % (ef, n) in err and "더한 요소 %d 개" % count in err, err)
            check(tag + " : 글이 elform 단계와 target_elform %d 를 말한다" % to, "`type: elform`" in err and "`target_elform: %d`" % to in err, err)
            for where, kw in (("앞", dict(before=(to,))), ("뒤", dict(after=(to,)))):
                rc, log, out = assemble(d, "base.k", detail + ".k", **kw)
                got = read(out) if out else (set(), [], None)
                check(tag + " : elform %d 를 %s에 두면 rc 0 · ELFORM %d · 요소 %d 개" % (to, where, to, count),
                      rc == 0 and got[2] == to and len(got[1]) == count, log if out is None else got[1:])


def part_c(d):
    print("\n[C] 상세 메시가 2차 솔리드")
    with open(os.path.join(d, "base.k"), "w") as f:
        f.write(deck("hex", 1))
    for detail, count in (("tet10", 6 * NX), ("hex20", NX)):
        rc, log, out = assemble(d, "base.k", detail + ".k")
        if not check("%s 상세 메시 : rc 0" % detail, rc == 0 and out is not None, log):
            continue
        nodes, elems, _ = read(out)
        used = {n for e in elems for n in e}
        orphan = len(nodes - used)
        check("%s 상세 메시 : 산출의 요소 %d 개가 코너만 쓴다" % (detail, count), len(elems) == count and all(len(e) == 8 for e in elems), elems[:2])
        warn = [l for l in log.split("\n") if "[WARN]" in l and "중간절점" in l]
        m = re.search(r"2차 솔리드 (\d+) 개.*중간절점 (\d+) 개", warn[0]) if warn else None
        check("%s 상세 메시 : [WARN] 한 줄 · 요소 %d 개 · 남는 중간절점 %d 개" % (detail, count, orphan),
              len(warn) == 1 and m is not None and (int(m.group(1)), int(m.group(2))) == (count, orphan) and orphan > 0, warn or log)
        check("%s 상세 메시 : 글이 cleanup-nodes 를 말한다" % detail, bool(warn) and "cleanup-nodes" in warn[0], warn)
        with open(os.path.join(d, "c.yaml"), "w") as f:
            f.write("model: out.k\noutput: clean.k\nmode: safe\n")
        rc, log = run(d, "cleanup-nodes", "c.yaml")
        clean = read(open(os.path.join(d, "clean.k")).read()) if os.path.exists(os.path.join(d, "clean.k")) else (set([0]), [], None)
        check("%s 상세 메시 : cleanup-nodes 뒤에 남는 절점 0 · 요소 %d 개" % (detail, count),
              rc == 0 and clean[0] == {n for e in clean[1] for n in e} and len(clean[1]) == count, log)
        if os.path.exists(os.path.join(d, "clean.k")):
            os.remove(os.path.join(d, "clean.k"))


def part_d(d):
    print("\n[D] 1차 대상 · 1차 상세 메시")
    for base, ef in (("hex", 1), ("tet", 10)):
        with open(os.path.join(d, "base.k"), "w") as f:
            f.write(deck(base, ef))
        for detail, count in (("hex", NX), ("tet", 6 * NX)):
            rc, log, out = assemble(d, "base.k", detail + ".k")
            check("%s ← %s : rc 0 · 요소 %d 개 · 그 글 없음" % (base, detail, count),
                  rc == 0 and out is not None and len(read(out)[1]) == count and "중간절점" not in log and "2차" not in log, log)


def two_parts():
    """PID 1(10 절점 사면체 · ELFORM 17)과, 그 뒤에 y + 5 만큼 떨어진 PID 2(육면체 · ELFORM 1) 덱"""
    first, second = deck("tet10", 17).split("\n")[:-2], []
    mode = ""
    for l in deck("hex", 1).split("\n")[1:]:
        if l.startswith("*"):
            mode = l
        elif mode == "*NODE":
            l = "%8d%16s%16.8f%16s" % (int(l[:8]) + 1000, l[8:24], float(l[24:40]) + 5.0, l[40:56])
        elif mode == "*ELEMENT_SOLID":
            l = "%8d%8d" % (int(l[:8]) + 1000, 2) + "".join("%8d" % (int(l[k:k + 8]) + 1000) for k in range(16, len(l), 8))
        elif mode == "*PART" and l != "box":
            l = "%10d%10d%10d" % (2, 2, 1)
        elif mode == "*SECTION_SOLID":
            l = "%10d%10d" % (2, 1)
        if mode != "*MAT_ELASTIC":
            second.append(l)
    return "\n".join(first + second)


def part_e(d):
    print("\n[E] 파트 둘 — 하나만 2차")
    with open(os.path.join(d, "two.k"), "w") as f:
        f.write(two_parts())
    with open(os.path.join(d, "e.yaml"), "w") as f:
        f.write("base_model: two.k\noutput: e_out\noperations:\n")
        for pid in (1, 2):
            f.write("  - type: replace\n    target_pid: %d\n    detail_flat: hex.k\n    simple_bent: bent.k\n" % pid)
    rc, log = run(d, "assemble", "e.yaml")
    err = " ".join(l for l in log.split("\n") if "[ERROR]" in l)
    check("파트 둘 : rc 1 · 파일 없음 · 두 파트의 수가 다 어긋난다", rc == 1 and not os.path.exists(os.path.join(d, "e_out.k"))
          and "PID 1: 기대" in err and "PID 2: 기대" in err, err or log)
    check("파트 둘 : 까닭은 2차인 PID 1 만 말한다", "PID 1 의 섹션은 ELFORM 17(10 절점)" in err and "PID 2 의 섹션" not in err, err)


def part_f(d):
    print("\n[F] 같은 실행의 앞 elform 이 2차로 바꾼 섹션")
    rc, log, out = assemble(d, "hex.k", "hex.k", before=(23,))
    err = " ".join(l for l in log.split("\n") if "[ERROR]" in l)
    check("hex → ELFORM 23 → replace : rc 1 · 파일 없음 · 글이 ELFORM 23(20 절점)을 말한다",
          rc == 1 and out is None and "ELFORM 23(20 절점)" in err and "더한 요소 %d 개" % NX in err, err or log)


def renumber(text, k):
    """덱의 절점 · 요소 번호를 k 배로(한 줄 육면체 카드만)"""
    out, mode = [], ""
    for l in text.split("\n"):
        if l.startswith("*"):
            mode = l
        elif mode == "*NODE":
            l = "%8d%s" % (int(l[:8]) * k, l[8:])
        elif mode == "*ELEMENT_SOLID":
            l = "%8d%s" % (int(l[:8]) * k, l[8:16]) + "".join("%8d" % (int(l[c:c + 8]) * k) for c in range(16, len(l), 8))
        out.append(l)
    return "\n".join(out)


def ids(text):
    """산출의 (절점 번호 목록, 요소 번호 목록) — 겹친 것도 센다"""
    got, mode = {"*NODE": [], "*ELEMENT_SOLID": []}, ""
    for l in text.split("\n"):
        if l.startswith("*"):
            mode = l.strip().upper()
        elif mode in got and l.strip() and not l.startswith("$"):
            got[mode].append(int(l[:8]))
    return got["*NODE"], got["*ELEMENT_SOLID"]


def part_g(d):
    print("\n[G] 번호가 띄엄띄엄한 상세 메시 둘")
    with open(os.path.join(d, "g1.k"), "w") as f:
        f.write(two_parts().replace("%10d%10d\n*MAT" % (1, 17), "%10d%10d\n*MAT" % (1, 10)))
    for k in (1, 2, 3):      # 절점 16 개 · 요소 3 개 — 2 배면 절점, 3 배면 요소 번호가 겹쳤다
        with open(os.path.join(d, "gd.k"), "w") as f:
            f.write(renumber(deck("hex", 1), k))
        with open(os.path.join(d, "g.yaml"), "w") as f:
            f.write("base_model: g1.k\noutput: g_out\noperations:\n")
            for pid in (1, 2):
                f.write("  - type: replace\n    target_pid: %d\n    detail_flat: gd.k\n    simple_bent: bent.k\n" % pid)
        rc, log = run(d, "assemble", "g.yaml")
        out = os.path.join(d, "g_out.k")
        n, e = ids(open(out).read()) if os.path.exists(out) else ([], [])
        check("번호 %d 배 : rc 0 · 요소 %d 개 · 절점 번호와 요소 번호가 저마다 하나뿐이다" % (k, 2 * NX), rc == 0 and len(e) == 2 * NX and len(set(e)) == len(e) and
              len(n) > 0 and len(set(n)) == len(n), (rc, sorted(x for x in set(n) if n.count(x) > 1), e, log[-300:]))
        if os.path.exists(out):
            os.remove(out)


def cut(text, *kws):
    """앞머리가 kws 인 키워드 블록을 뺀다"""
    return "".join(b for b in re.split(r"(?m)^(?=\*)", text) if not b.startswith(kws))


def wide(text, n):
    """20 절점 카드를 n 절점 카드로 — 모자란 칸은 있는 절점 17 로 채운다(개수만 본다 · 15 면 자른다)"""
    out, on = [], False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l == "*ELEMENT_SOLID"
        elif on and len(l.split()) == 2:
            card = []
        elif on and l:
            card += l.split()
            if len(card) == 20:
                card = (card + ["17"] * n)[:n]
                out += ["".join("%8s" % c for c in card[k:k + 10]) for k in range(0, n, 10)]
            continue
        out.append(l)
    return "\n".join(out)


def part_i(d):
    print("\n[I] 코너 차례를 모르는 2차 솔리드")
    for n, ef in ((15, 26), (21, 25), (40, 28)):
        full = wide(deck("hex20", ef), n)
        for tag, text, word in (("섹션 있음", full, "ELFORM %d" % ef), ("섹션 없음", cut(full, "*SECTION"), "ELFORM 을 모름 · *SECTION_SOLID 가 덱에 없거나")):
            with open(os.path.join(d, "i.k"), "w") as f:
                f.write(text)
            rc, log, out = assemble(d, "base.k", "i.k")
            err = " ".join(l for l in log.split("\n") if "[ERROR]" in l)
            check("%d 절점 · %s : rc 1 · 파일 없음 · PID 1 · 까닭 · 1차 요소로 만든 파일을 달라고 말한다" % (n, tag), rc == 1 and out is None and "PID 1(" + word in err and "1차 요소로 만든 파일" in err, err or log)


def part_h(d):
    print("\n[H] 섹션이 없는 상세 메시")
    with open(os.path.join(d, "base.k"), "w") as f:
        f.write(deck("hex", 1))
    with open(os.path.join(d, "hex27.k"), "w") as f:
        f.write(wide(deck("hex20", 24), 27))
    for kind, ef, count in (("tet10", 16, 6 * NX), ("hex20", 23, NX), ("hex27", 24, NX)):
        for tag, kws in (("섹션 없음", ("*SECTION",)), ("파트 · 섹션 없음", ("*SECTION", "*PART"))):
            with open(os.path.join(d, "h.k"), "w") as f:
                f.write(cut(open(os.path.join(d, kind + ".k")).read(), *kws))
            rc, log, out = assemble(d, "base.k", "h.k")
            got = read(out) if rc == 0 and out else None
            rc2, _, out2 = assemble(d, "base.k", kind + ".k")
            check("%s · %s : 섹션이 있는 것과 같은 요소 %d 개 · 2차 솔리드를 코너만 넣었다고 말한다" % (kind, tag, count), rc2 == 0 and got is not None and
                  got[1] == read(out2)[1] and len(got[1]) == count and "2차 솔리드 %d 개를 코너 절점만으로 넣었다" % count in log, log)
    two = re.sub(r"(?m)^( {7}\d {7}1)((?: {6}[ \d]\d){8})$", r"\1\n\2", cut(deck("hex", 1), "*SECTION"))
    with open(os.path.join(d, "h.k"), "w") as f:
        f.write(two)
    rc, log, out = assemble(d, "base.k", "h.k")
    check("여덟 절점 두 줄 카드 · 섹션 없음 : 그대로 rc 0 · 요소 %d 개" % NX, two.count("\n") == cut(deck("hex", 1), "*SECTION").count("\n") + NX and rc == 0 and
          out is not None and len(read(out)[1]) == NX, log)
    with open(os.path.join(d, "h.k"), "w") as f:
        f.write(cut(deck("hex", 1), "*SECTION"))
    rc, log, out = assemble(d, "base.k", "h.k")
    check("여덟 절점 한 줄 카드 · 섹션 없음 : 그대로 rc 0 · 요소 %d 개" % NX, rc == 0 and out is not None and len(read(out)[1]) == NX, log)


def main():
    global BIN
    if len(sys.argv) < 2:
        print("usage: test_replace_second_order.py <KooRemapper 바이너리>")
        return 2
    BIN = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="kr_rep2_")
    try:
        for kind, ef in (("hex", 1), ("tet", 10), ("tet10", 17), ("hex20", 23)):
            with open(os.path.join(d, kind + ".k"), "w") as f:
                f.write(deck(kind, ef))
        with open(os.path.join(d, "bent.k"), "w") as f:
            f.write(deck("hex", 1))
        part_a_b(d)
        part_c(d)
        part_d(d)
        part_e(d)
        part_f(d)
        part_g(d)
        part_h(d)
        part_i(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s" % ("ALL PASS" if not FAILS else "%d FAIL" % len(FAILS)))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
