#!/usr/bin/env python3
# *NODE 줄의 NID 가 X 와 붙고 TC · RC 칸이 있는 줄을 고정폭으로 읽는지 보는 회귀 시험(12차 K23 갈래가 찾은 리더 결함)
"""NID 가 X 와 붙은 *NODE 줄(2026-12-19 · 12차 K23 갈래 — 말뭉치 /data 의 drop_attitude/taylor_A.k 에서 찾음).

왜 이 시험이 있나.

  표준 *NODE 카드는 (I8,3E16,2I8)이다(Vol_I *NODE). X 가 음수이고 NID 칸이 꽉 차면 「       1-1.084202172E-19 2.119999938E-02 …」 처럼 NID 와
  X 사이에 빈칸이 없다. 공용 리더(KFileReader)는 자유형식을 먼저 보고, 좌표 토큰(둘째 ~ 넷째)만 「붙은 숫자」 인지 보았다 — 첫 토큰
  「1-1.084202172E-19」 는 보지 않았다. 그래서 TC · RC 칸이 있어 토큰이 넷 이상이면 자유형식으로 읽어 NID 1 · X = 참 Y · Y = 참 Z · Z = TC 로
  한 칸씩 밀렸다(rc 0 · 말 없음 — info 의 bbox 최대 (0.0212, 3.0, 3.0) · hex20 의 중간절점이 z = 0.5). shellmap 의 리더(ShellReader)는 붙은
  숫자를 아예 보지 않았다. 말뭉치(저장소 339 · /data 554)에 NID 가 붙은 줄이 있는 덱 28 · 그 가운데 TC · RC 토큰까지 있는 덱 9.

무엇을 보나.
  G-1 ★표준 8 칸 · 붙은 NID · TC · RC — info 의 Min · Max bound 가 고정폭으로 읽은 참값
  G-2 ★같은 덱을 CRLF · 줄 끝 빈칸으로
  G-3 ★I10 덱(*KEYWORD I10=Y — NID 10 칸)
  G-4 붙은 NID · TC · RC 없음(토큰 셋 — 예전에도 고정폭) · 빈칸으로 가른 자유형식 줄(TC · RC 까지)은 그대로 자유형식
  G-5 ★hex20 의 중간절점이 모서리 가운데(붙은 줄 덱)
  G-6 ★shellmap — 굽은 셸의 절점 줄을 붙은 꼴(TC · RC)로 바꿔도 산출이 빈칸 꼴과 같다
  시작 판(8ebc61a9)에서 빨강 — 시험 끝에 센다.

usage: test_node_glued_id.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


# 2 × 1 × 1 육면체 — 모든 X 가 음수(붙는다) · 몇 절점에 TC 1
PTS = {1: (-1.0e-19, 0.0212, 0.0016), 2: (-5.333333393e-4, 0.0212, 0.0016), 3: (-1.066666679e-3, 0.0212, 0.0016),
       4: (-1.0e-19, 0.0222, 0.0016), 5: (-5.333333393e-4, 0.0222, 0.0016), 6: (-1.066666679e-3, 0.0222, 0.0016),
       7: (-1.0e-19, 0.0212, 0.0026), 8: (-5.333333393e-4, 0.0212, 0.0026), 9: (-1.066666679e-3, 0.0212, 0.0026),
       10: (-1.0e-19, 0.0222, 0.0026), 11: (-5.333333393e-4, 0.0222, 0.0026), 12: (-1.066666679e-3, 0.0222, 0.0026)}
TC = {1: 1, 7: 2}


def node_line(n, p, w=8, tcrc=True):
    s = "%*d%16.9E%16.9E%16.9E" % (w, n, *p)
    if tcrc:
        s += "%*d%*d" % (w, TC.get(n, 0), w, 0)
    return s


def deck(w=8, tcrc=True, crlf=False, tail=""):
    head = "*KEYWORD I10=Y" if w == 10 else "*KEYWORD"
    L = [head, "*NODE"] + [node_line(n, p, w, tcrc) + tail for n, p in sorted(PTS.items())]
    L += ["*ELEMENT_SOLID", "".join("%*d" % (w, v) for v in (1, 1, 1, 2, 5, 4, 7, 8, 11, 10)),
          "".join("%*d" % (w, v) for v in (2, 1, 2, 3, 6, 5, 8, 9, 12, 11)),
          "*PART", "p", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 1),
          "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.8E-9", "210000", "0.3"), "*END"]
    return ("\r\n" if crlf else "\n").join(L) + ("\r\n" if crlf else "\n")


def bounds(out):
    lo = re.search(r"Min bound:\s*\(([^)]*)\)", out)
    hi = re.search(r"Max bound:\s*\(([^)]*)\)", out)
    if not lo or not hi:
        return None
    return tuple(float(x) for x in lo.group(1).split(",")), tuple(float(x) for x in hi.group(1).split(","))


TRUE = (tuple(min(p[k] for p in PTS.values()) for k in range(3)), tuple(max(p[k] for p in PTS.values()) for k in range(3)))


def near(a, b):
    return a is not None and all(abs(a[i][k] - b[i][k]) < 1e-6 for i in range(2) for k in range(3))


def main():
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="glued_")
    try:
        print("G-1 · G-2 · G-3  info 의 bbox")
        for tag, kw in (("G-1 표준 8 칸 · TC · RC", {}), ("G-2 CRLF · 줄 끝 빈칸", {"crlf": True, "tail": " "}), ("G-3 I10 덱", {"w": 10})):
            d = os.path.join(root, tag.split()[0])
            os.makedirs(d)
            open(os.path.join(d, "m.k"), "w", newline="").write(deck(**kw))
            rc, out = run(binary, d, "info", "m.k")
            b = bounds(out)
            check("★%s — Min · Max bound 가 참값(%s)" % (tag, TRUE), rc == 0 and near(b, TRUE), (rc, b, out[-400:]))
        print("G-4  예전에도 맞던 꼴")
        d = os.path.join(root, "G-4")
        os.makedirs(d)
        open(os.path.join(d, "a.k"), "w").write(deck(tcrc=False))
        rc, out = run(binary, d, "info", "a.k")
        check("G-4a 붙은 NID · TC · RC 없음 — 참값", rc == 0 and near(bounds(out), TRUE), out[-300:])
        free = deck().split("\n")
        i0 = free.index("*NODE") + 1
        for i, (n, p) in enumerate(sorted(PTS.items())):
            free[i0 + i] = "%d %.9E %.9E %.9E %d 0" % (n, p[0], p[1], p[2], TC.get(n, 0))
        open(os.path.join(d, "b.k"), "w").write("\n".join(free))
        rc, out = run(binary, d, "info", "b.k")
        check("G-4b 빈칸으로 가른 자유형식(TC · RC 까지) — 참값", rc == 0 and near(bounds(out), TRUE), out[-300:])
        print("G-5  hex20 의 중간절점")
        d = os.path.join(root, "G-5")
        os.makedirs(d)
        open(os.path.join(d, "m.k"), "w").write(deck())
        open(os.path.join(d, "c.yaml"), "w").write("base_model: m.k\noutput: o\noperations:\n  - type: hex20\n")
        rc, out = run(binary, d, "convert", "c.yaml")
        mids = {}
        if rc == 0:
            on = False
            for l in open(os.path.join(d, "o.k")):
                if l.startswith("*"):
                    on = l.strip().upper() == "*NODE"
                    continue
                if on and l.strip():
                    n = int(l[:8])
                    if n > 12:
                        mids[n] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
        # 모서리 1-2 의 가운데가 있어야 한다
        want = tuple((PTS[1][k] + PTS[2][k]) / 2 for k in range(3))
        ok = any(all(abs(m[k] - want[k]) < 1e-9 for k in range(3)) for m in mids.values())
        inbox = all(TRUE[0][k] - 1e-9 <= m[k] <= TRUE[1][k] + 1e-9 for m in mids.values() for k in range(3))
        check("★G-5 hex20 — 새 중간절점 %d 개가 모두 덱 상자 안 · 모서리 1-2 의 가운데 %s 가 있다" % (len(mids), want), rc == 0 and ok and inbox and len(mids) == 20,
              (rc, list(mids.values())[:3], out[-300:]))
        print("G-6  shellmap 의 굽은 셸 리더")
        d = os.path.join(root, "G-6")
        os.makedirs(d)
        bent = open(os.path.join(REPO, "tests", "test_shell_bent.k")).read().split("\n")
        flat = os.path.join(REPO, "tests", "test_shell_flat.k")
        shutil.copy(flat, os.path.join(d, "flat.k"))
        glued, spaced, on, nchg = [], [], False, 0
        for l in bent:
            if l.startswith("*"):
                on = l.strip().upper() == "*NODE"
                glued.append(l); spaced.append(l)
                continue
            if on and l.strip() and not l.startswith("$"):
                t = l.split(",") if "," in l else l.split()
                n, p = int(t[0]), [float(x) for x in t[1:4]]
                p[0] = -abs(p[0]) - 1.0          # X 를 음수로 — NID 와 붙는다
                glued.append("%8d%16.9E%16.9E%16.9E%8d%8d" % (n, *p, 0, 0))
                spaced.append("%8d %15.8E %15.8E %15.8E %7d %7d" % (n, *p, 0, 0))
                nchg += 1
                continue
            glued.append(l); spaced.append(l)
        open(os.path.join(d, "g.k"), "w").write("\n".join(glued))
        open(os.path.join(d, "s.k"), "w").write("\n".join(spaced))
        rg, og = run(binary, d, "shellmap", "g.k", "flat.k", "og.k")
        rs, os_ = run(binary, d, "shellmap", "s.k", "flat.k", "os.k")

        def coords(p):
            out, on = [], False
            for l in open(p):
                if l.startswith("*"):
                    on = l.strip().upper().startswith("*NODE")
                    continue
                if on and l.strip() and not l.startswith("$"):
                    t = l.split(",") if "," in l else [l[:8], l[8:24], l[24:40], l[40:56]]
                    out.append(tuple(round(float(x), 5) for x in t[1:4]))
            return out
        same = rg == 0 and rs == 0 and coords(os.path.join(d, "og.k")) == coords(os.path.join(d, "os.k"))
        check("★G-6 shellmap — 붙은 꼴(절점 %d 줄) 산출 = 빈칸 꼴 산출" % nchg, same and nchg > 0, (rg, rs, og[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        sys.exit(1)
    print("OK %d" % len(OKS))


if __name__ == "__main__":
    main()
