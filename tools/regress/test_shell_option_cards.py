#!/usr/bin/env python3
# 맨 셸 덧카드(*ELEMENT_SHELL_THICKNESS · _BETA · _MCID · _OFFSET · _DOF)를 refine · quad8 · tria6 · 셸 내림이 물려주는지 수치로 보는 회귀 시험(2026-12-04 · F2)
"""맨 셸 덧카드 물려주기(사용자 결정 2026-12-04 「열셋 모두 고친다」 F2).

왜 이 시험이 있나.

  *ELEMENT_SHELL_THICKNESS · _BETA · _MCID(Card 2: THIC1-4 + BETA · MCID · 중간절점이면 Card 3: THIC5-8) · _OFFSET(Card 4) · _DOF(Card 5)
  (Vol_I *ELEMENT_SHELL)는 맨 셸 갈래가 읽어 변형 표에 없었다. 예전엔
    · refine 이 자식을 맨 *ELEMENT_SHELL 로 써 덧카드(절점 두께 · BETA · MCID · OFFSET)를 글 없이 버렸다(rc 0)
    · quad8 · tria6 · 셸 내림이 Card 1 만 고쳐 쓰고 Card 2 · 3 · 4 를 버렸다 — 키워드만 남은 깨진 덱(다음 요소의 Card 1 을 두께로 읽는다 ·
      StepForge assembled.k 실측)
  이제 같은 요소 규칙으로 물려준다 — 차수 바꿈은 같은 요소: Card 2 · 4 · 5 그대로, 중간절점이 생기면 Card 3(THIC5-8 = 모서리 두 끝의 평균)을
  더하고 사라지면 뺀다. refine 자식은 부모의 키워드 · 덧카드를 받고 THIC 는 자식 코너 자리에서 부모 절점 두께를 보간한다(사각형 쌍선형 ·
  삼각형 무게중심). BETA · MCID(다섯째 칸) · OFFSET · DOF 줄은 그대로. THIC 0 은 섹션 두께(Vol_I Remark 6)로 셈한다(넷 다 0 이면 0 그대로).

무엇을 보나(덱 — 사각형 파트 1 `_THICKNESS_OFFSET`(THIC 1 2 3 4 · BETA 30 · OFFSET 0.25) · 삼각형 파트 2 `_THICKNESS`(1 2 4) · 섹션 T1 0.5).
  P-1 ★quad8 — Card 2 그대로 · Card 3 = 모서리 평균(1e-12) · OFFSET 줄 그대로 · 카드마다 넷 줄 · info --strict rc 0
  P-2 ★tria6 — 필드 k 의 THIC 가 그 절점의 두께(모서리 가운데는 두 끝의 평균) — 카드 꼴을 가리지 않고 절점으로 잰다
  P-3 ★셸 내림(elform 2) — Card 3 이 빠지고 Card 2 · OFFSET 그대로 · 삼각형 THIC4 = THIC3
  P-4 ★refine 2 · 3 — 자식이 부모 키워드에 · THIC = 부모 쌍선형 · 무게중심 보간(1e-9) · BETA 30 · OFFSET 0.25 그대로 · strict rc 0
  P-5 ★_BETA · _MCID(THIC 0) — refine 자식 THIC 0 그대로 · BETA · MCID 칸 그대로
  P-6 ★THIC 0 섞임 — 0 인 끝은 섹션 T1(0.5)로 셈한 평균
  P-7 ★콤마 Card 2 — 자식도 콤마 Card 2
  P-8 ★_THICKNESS_DOF quad8 — Card 2 · 새 Card 3 · Card 5(NS) 차례

usage: test_shell_option_cards.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def read(path):
    return open(path, encoding="utf-8", errors="replace").read()


def real(f):
    f = f.strip()
    return float(f.replace("d", "e").replace("D", "e")) if f else 0.0


def thick_fields(line):
    if "," in line:
        f = line.split(",")
        return [real(x) for x in f[:4]], ",".join(f[4:])
    return [real(line[16 * k:16 * k + 16]) for k in range(4)], line[64:]


def deck(card2_quad=None, extra_kw=""):
    pts = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0), (4, 0, 0), (4, 2, 0)]
    c2 = card2_quad or "%16.1f%16.1f%16.1f%16.1f%16.1f" % (1.0, 2.0, 3.0, 4.0, 30.0)
    return "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(pts)] + [
        "*NODE_SCALAR", "%8d%5d" % (901, 1),
        "*PART", "plate", "%10d%10d%10d" % (1, 1, 1),
        "*PART", "tri", "%10d%10d%10d" % (2, 2, 1),
        "*SECTION_SHELL", "%10d%10d%10.1f%10d" % (1, 16, 1.0, 2), "%10.1f%10.1f%10.1f%10.1f" % (0.5, 0.5, 0.5, 0.5),
        "*SECTION_SHELL", "%10d%10d%10.1f%10d" % (2, 16, 1.0, 2), "%10.1f%10.1f%10.1f%10.1f" % (0.5, 0.5, 0.5, 0.5),
        "*MAT_ELASTIC", "%10d%10.1e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
        "*ELEMENT_SHELL_THICKNESS_OFFSET" + extra_kw, "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4), c2, "%16.2f" % 0.25] +
        (["%16s%8d%8d%8d%8d" % ("", 901, 0, 0, 0)] if extra_kw == "_DOF" else []) + [
        "*ELEMENT_SHELL_THICKNESS", "%8d%8d%8d%8d%8d%8d" % (2, 2, 2, 5, 6, 6), "%16.1f%16.1f%16.1f%16.1f" % (1.0, 2.0, 4.0, 4.0),
        "*END", ""])


def deck_beta_mcid():
    pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 0, 0), (2, 1, 0)]
    return "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(pts)] + [
        "*PART", "beta", "%10d%10d%10d" % (1, 1, 1), "*PART", "mcid", "%10d%10d%10d" % (2, 1, 1),
        "*SECTION_SHELL", "%10d%10d%10.1f%10d" % (1, 16, 1.0, 2), "%10.1f%10.1f%10.1f%10.1f" % (0.5, 0.5, 0.5, 0.5),
        "*MAT_ELASTIC", "%10d%10.1e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
        "*DEFINE_COORDINATE_SYSTEM", "%10d" % 7, "%10.1f%10.1f%10.1f%10.1f%10.1f%10.1f" % (0, 0, 0, 1, 0, 0), "%10.1f%10.1f%10.1f" % (0, 1, 0),
        "*ELEMENT_SHELL_BETA", "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4), " 0.000000000e+00 0.000000000e+00 0.000000000e+00 0.000000000e+00 3.000000000e+01",
        "*ELEMENT_SHELL_MCID", "%8d%8d%8d%8d%8d%8d" % (2, 2, 2, 5, 6, 3), " 0.000000000e+00 0.000000000e+00 0.000000000e+00 0.000000000e+00               7",
        "*END", ""])


def nodes_of(text):
    out, on = {}, False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if on and l.strip() and not l.startswith("$"):
            out[int(l[:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
    return out


def shell_cards(text):
    """*ELEMENT_SHELL_* 블록의 카드 — EID → (키워드, Card 1 절점 여덟, 뒤 줄들). 줄 수는 키워드 옵션 · 중간절점으로."""
    out, kw, rows = {}, None, []

    def flush():
        if not kw or not kw.startswith("*ELEMENT_SHELL"):
            return
        opts = kw[len("*ELEMENT_SHELL"):].split("_")
        thick = any(o in ("THICKNESS", "BETA", "MCID") for o in opts)
        extra = ("OFFSET" in opts) + ("DOF" in opts)
        i = 0
        while i < len(rows):
            l = rows[i]
            try:
                f = [int(l[k:k + 8]) if l[k:k + 8].strip() else 0 for k in range(0, 80, 8)]
            except ValueError:   # 카드 경계가 어긋났다(덧카드 줄을 Card 1 로 읽었다) — 그 블록은 깨졌다
                out[-1 - len(out)] = ("BROKEN " + kw, [], rows[i:])
                return
            mid = any(f[6:10])
            n = 1 + (1 + mid if thick else 0) + extra
            out[f[0]] = (kw, f[2:10], rows[i + 1:i + n])
            i += n
    for l in text.split("\n"):
        if l.startswith("*"):
            flush()
            kw, rows = l.split()[0].upper(), []
            continue
        if kw and l.strip() and not l.startswith("$"):
            rows.append(l)
    flush()
    return out


def strict(binary, d, f):
    return run(binary, d, "info", f, "--strict")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="shell_opt_")
    T = {1: 1.0, 2: 2.0, 3: 3.0, 4: 4.0}      # 파트 1 절점 두께
    TT = {2: 1.0, 5: 2.0, 6: 4.0}             # 파트 2 절점 두께
    try:
        write(os.path.join(d, "m.k"), deck())
        print("[P-1 · P-2] quad8 · tria6")
        write(os.path.join(d, "q.yaml"), "base_model: m.k\noutput: q\noperations:\n  - type: quad8\n    target_pid: 1\n  - type: tria6\n    target_pid: 2\n")
        rc, out = run(binary, d, "assemble", "q.yaml")
        t = read(os.path.join(d, "q.k")) if rc == 0 else ""
        nn, sc = nodes_of(t), shell_cards(t)
        check("P-1 rc 0", rc == 0, out[-300:])
        kw, n1, rest = sc.get(1, (None, [], []))
        ok = len(rest) == 3 and rest[0] == "%16.1f%16.1f%16.1f%16.1f%16.1f" % (1.0, 2.0, 3.0, 4.0, 30.0) and rest[2].strip() == "0.25"
        exp = [(T[1] + T[2]) / 2, (T[2] + T[3]) / 2, (T[3] + T[4]) / 2, (T[4] + T[1]) / 2]
        got = thick_fields(rest[1])[0] if len(rest) == 3 else []
        check("P-1 ★Card 2 · OFFSET 그대로 · Card 3 = 모서리 평균 1.5 2.5 3.5 2.5(1e-12)",
              ok and len(got) == 4 and all(abs(a - b) < 1e-12 for a, b in zip(got, exp)), (kw, n1, rest))
        def thick_at(node, tmap, corners):
            if node in tmap:
                return tmap[node]
            p = nn[node]
            for a in corners:
                for b in corners:
                    if a < b and all(abs((nn[a][k] + nn[b][k]) / 2 - p[k]) < 1e-9 for k in range(3)):
                        return (tmap[a] + tmap[b]) / 2
            return None
        kw2, n2, rest2 = sc.get(2, (None, [], []))
        vals = (thick_fields(rest2[0])[0] + (thick_fields(rest2[1])[0] if len(rest2) > 1 else [0.0] * 4)) if rest2 else []
        want = [thick_at(v, TT, (2, 5, 6)) if v else 0.0 for v in n2]
        check("P-2 ★tria6 — 필드마다 THIC 가 그 절점의 두께(모서리 가운데는 두 끝의 평균)",
              len(vals) == 8 and None not in want and all(abs(a - b) < 1e-12 for a, b in zip(vals, want)), (n2, vals, want))
        rc2, o2 = strict(binary, d, "q.k")
        check("P-1 되읽기 info --strict rc 0", rc2 == 0, o2[-300:])

        print("[P-3] 셸 내림")
        write(os.path.join(d, "dn.yaml"), "base_model: q.k\noutput: dn\noperations:\n  - type: elform\n    target_elform: 2\n")
        rc, out = run(binary, d, "assemble", "dn.yaml")
        t = read(os.path.join(d, "dn.k")) if rc == 0 else ""
        sc = shell_cards(t)
        kw, n1, rest = sc.get(1, (None, [], []))
        check("P-3 ★사각형 — Card 3 빠짐 · Card 2 · OFFSET 그대로 · 4 절점",
              rc == 0 and n1[4:] == [0, 0, 0, 0] and len(rest) == 2 and rest[0] == "%16.1f%16.1f%16.1f%16.1f%16.1f" % (1.0, 2.0, 3.0, 4.0, 30.0)
              and rest[1].strip() == "0.25", (rc, n1, rest, out[-200:]))
        kw2, n2, rest2 = sc.get(2, (None, [], []))
        got = thick_fields(rest2[0])[0] if rest2 else []
        check("P-3 ★삼각형 — N4 = N3 · THIC 1 2 4 4(THIC4 = THIC3) · Card 3 없음",
              n2[:4] == [2, 5, 6, 6] and len(rest2) == 1 and got == [1.0, 2.0, 4.0, 4.0], (n2, rest2))
        check("P-3 되읽기 info --strict rc 0", strict(binary, d, "dn.k")[0] == 0)

        print("[P-4] refine 2 · 3")
        for ratio in (2, 3):
            write(os.path.join(d, "r%d.yaml" % ratio), "base_model: m.k\noutput: r%d\noperations:\n  - type: refine\n    ratio: %d\n" % (ratio, ratio))
            rc, out = run(binary, d, "assemble", "r%d.yaml" % ratio)
            t = read(os.path.join(d, "r%d.k" % ratio)) if rc == 0 else ""
            nn, sc = nodes_of(t), shell_cards(t)
            quads = {e: v for e, v in sc.items() if v[0] == "*ELEMENT_SHELL_THICKNESS_OFFSET"}
            tris = {e: v for e, v in sc.items() if v[0] == "*ELEMENT_SHELL_THICKNESS"}
            bad = []
            for e, (kw, ns, rest) in quads.items():
                th, fifth = thick_fields(rest[0])
                for k in range(4):   # 사각형 (0,0)-(2,2) — 쌍선형 = (1-s)(1-t)1 + s(1-t)2 + st 3 + (1-s)t 4 · s = x/2 · t = y/2
                    s_, t_ = nn[ns[k]][0] / 2, nn[ns[k]][1] / 2
                    w = (1 - s_) * (1 - t_) * 1 + s_ * (1 - t_) * 2 + s_ * t_ * 3 + (1 - s_) * t_ * 4
                    if abs(th[k] - w) > 1e-9:
                        bad.append((e, k, th[k], w))
                if real(fifth) != 30.0 or rest[1].strip() != "0.25":
                    bad.append((e, "beta/offset", fifth, rest[1:]))
            for e, (kw, ns, rest) in tris.items():
                th = thick_fields(rest[0])[0]
                for k in range(4):   # 삼각형 (2,0) (4,0) (4,2) — 무게중심
                    x, y = nn[ns[k]][0], nn[ns[k]][1]
                    l3 = y / 2
                    l2 = (x - 2) / 2 - l3
                    l1 = 1 - l2 - l3
                    w = l1 * 1 + l2 * 2 + l3 * 4
                    if abs(th[k] - w) > 1e-9:
                        bad.append((e, k, th[k], w))
            check("P-4 ★refine %d — 사각형 자식 %d · 삼각형 자식 %d 이 부모 키워드에 · THIC 보간(1e-9) · BETA 30 · OFFSET 0.25"
                  % (ratio, ratio * ratio, 4 if ratio == 2 else 9),
                  rc == 0 and len(quads) == ratio * ratio and len(tris) == (4 if ratio == 2 else 9) and not bad, (rc, len(quads), len(tris), bad[:4], out[-200:]))
            check("P-4 refine %d 되읽기 info --strict rc 0" % ratio, strict(binary, d, "r%d.k" % ratio)[0] == 0)

        print("[P-5] _BETA · _MCID(THIC 0)")
        write(os.path.join(d, "b.k"), deck_beta_mcid())
        write(os.path.join(d, "rb.yaml"), "base_model: b.k\noutput: rb\noperations:\n  - type: refine\n    ratio: 2\n")
        rc, out = run(binary, d, "assemble", "rb.yaml")
        t = read(os.path.join(d, "rb.k")) if rc == 0 else ""
        sc = shell_cards(t)
        beta = [v for v in sc.values() if v[0] == "*ELEMENT_SHELL_BETA"]
        mcid = [v for v in sc.values() if v[0] == "*ELEMENT_SHELL_MCID"]
        check("P-5 ★BETA 자식 4 · THIC 0 · BETA 30 그대로 / MCID 자식 4 · THIC 0 · MCID 7 그대로",
              rc == 0 and len(beta) == 4 and len(mcid) == 4 and
              all(thick_fields(r[0])[0] == [0.0] * 4 and real(thick_fields(r[0])[1]) == 30.0 for _, _, r in beta) and
              all(thick_fields(r[0])[0] == [0.0] * 4 and thick_fields(r[0])[1].strip() == "7" for _, _, r in mcid), (rc, beta[:1], mcid[:1], out[-200:]))
        check("P-5 되읽기 info --strict rc 0", strict(binary, d, "rb.k")[0] == 0)

        print("[P-6] THIC 0 섞임 — 섹션 T1")
        write(os.path.join(d, "z.k"), deck("%16.1f%16.1f%16.1f%16.1f%16.1f" % (0.0, 2.0, 3.0, 4.0, 30.0)))
        write(os.path.join(d, "zq.yaml"), "base_model: z.k\noutput: zq\noperations:\n  - type: quad8\n    target_pid: 1\n")
        rc, out = run(binary, d, "assemble", "zq.yaml")
        sc = shell_cards(read(os.path.join(d, "zq.k")) if rc == 0 else "")
        rest = sc.get(1, (None, [], []))[2]
        got = thick_fields(rest[1])[0] if len(rest) == 3 else []
        check("P-6 ★THIC1 0 → 섹션 0.5 로 셈 — Card 3 = 1.25 2.5 3.5 2.25", got == [1.25, 2.5, 3.5, 2.25], (rc, rest))

        print("[P-7] 콤마 Card 2")
        write(os.path.join(d, "c.k"), deck("1.0,2.0,3.0,4.0,30.0"))
        write(os.path.join(d, "rc.yaml"), "base_model: c.k\noutput: rc\noperations:\n  - type: refine\n    target_pid: 1\n    ratio: 2\n")
        rc, out = run(binary, d, "assemble", "rc.yaml")
        sc = shell_cards(read(os.path.join(d, "rc.k")) if rc == 0 else "")
        quads = [v for v in sc.values() if v[0] == "*ELEMENT_SHELL_THICKNESS_OFFSET"]
        check("P-7 ★자식 Card 2 가 콤마 꼴 · 다섯째 칸 30.0", rc == 0 and len(quads) == 4 and
              all("," in r[0] and r[0].rsplit(",", 1)[1] == "30.0" for _, _, r in quads), (rc, quads[:1]))

        print("[P-8] _THICKNESS_OFFSET_DOF quad8 — 차례")
        write(os.path.join(d, "f.k"), deck(extra_kw="_DOF"))
        write(os.path.join(d, "fq.yaml"), "base_model: f.k\noutput: fq\noperations:\n  - type: quad8\n    target_pid: 1\n")
        rc, out = run(binary, d, "assemble", "fq.yaml")
        sc = shell_cards(read(os.path.join(d, "fq.k")) if rc == 0 else "")
        kw, n1, rest = sc.get(1, (None, [], []))
        check("P-8 ★Card 2 · 새 Card 3 · OFFSET · DOF(NS 901) 차례",
              rc == 0 and len(rest) == 4 and thick_fields(rest[1])[0] == [1.5, 2.5, 3.5, 2.5] and rest[2].strip() == "0.25" and
              rest[3].split() == ["901", "0", "0", "0"], (rc, kw, rest, out[-200:]))
        check("P-8 되읽기 info --strict rc 0", strict(binary, d, "fq.k")[0] == 0)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:500])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
