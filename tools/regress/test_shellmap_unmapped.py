#!/usr/bin/env python3
# shellmap 이 옮기지 못한 절점 수와 그 때문에 뒤집힌 요소 수를 바로 말하는지 재는 회귀 시험
"""shellmap 의 옮기지 못한 절점 (2026-12-23).

무엇이 문제였나.

  펼친 셸 밖의 절점은 평판 자리에 그대로 남는다(rc 0). 글은 「N nodes could not be mapped」 를 두 번 내고 끝에 「Mapping completed: <전체> nodes mapped」 라
  했다. 옮긴 절점과 남은 절점을 함께 쓰는 요소가 뒤집혀도 말이 없었다.

무엇을 보나.
  A. 못 옮긴 절점이 있는 덱 — [WARN] 한 줄의 두 수가 산출에서 잰 수(자리가 평판과 같은 절점 · `info` 가 세는 음의 야코비안)와 같다 · 끝줄은 옮긴 수다 ·
     assemble 의 replace(shell_bent)도 같은 줄을 낸다 · 평판에서 이미 뒤집혀 있던 요소는 세지 않는다
  B. 모두 옮긴 덱(examples/shellmap_arc) — 그 글이 없고 끝줄은 전체 수다
  C. 삼각형 셸(2026-12-26) — N4 를 0 으로 적은 셸도 읽는다. 전엔 rc 0 으로 버려 옮긴 자리가 틀렸다

usage: test_shellmap_unmapped.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "shellmap_arc"))
FAILS = []


def check(name, cond, detail=""):
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-700:]))


def nodes(path, w=8):
    out, kw = {}, ""
    for l in open(path, encoding="utf-8"):
        if l[:1] == "*":
            kw = l.strip()
        elif kw == "*NODE" and l[:1] != "$" and l.strip():
            out[int(l[:w])] = l[w:]
    return out


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="smun_")

    def run(*a):
        p = subprocess.run([binary, *a], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        return p.returncode, p.stdout + p.stderr

    said = lambda log: [l for l in log.splitlines() if "[WARN]" in l and "옮기지 못했다" in l]
    done = lambda log: re.findall(r"Mapping completed: (\d+) nodes mapped", log)
    try:
        run("generate", "--dim-i", "20", "--dim-j", "5", "arc", "g")
        run("extract-surface", "g_bent.k", "top.k", "--face", "top", "--output-pid", "99", "--thickness", "0.5")
        rc, log = run("shellmap", "top.k", "g_flat_fine.k", "o.k")
        a, b = nodes(os.path.join(d, "g_flat_fine.k")), nodes(os.path.join(d, "o.k"))
        same = sum(a[k] == b.get(k) for k in a)
        neg = re.search(r"Negative Jacobian elements: (\d+)", run("info", "o.k")[1])
        neg0 = re.search(r"Negative Jacobian elements: (\d+)", run("info", "g_flat_fine.k")[1])
        w = said(log)
        check("A 전제 — 못 옮긴 절점 %d · 음의 야코비안 %s · 평판에는 음의 야코비안이 없다" % (same, neg and neg.group(1)), 0 < same < len(a) and neg and not neg0, (rc, log))
        check("A [WARN] 한 줄 — 절점 전체 · 못 옮긴 수 · 음의 야코비안 수가 산출과 같다", rc == 0 and len(w) == 1 and neg and
              "절점 %d 개 가운데 %d 개가" % (len(a), same) in w[0] and "음의 야코비안이 된 요소 %s 개" % neg.group(1) in w[0], (rc, w, log))
        check("A 끝줄은 옮긴 절점 수다", done(log) == [str(len(a) - same)], done(log))
        # 평판에서 이미 뒤집혀 있던 요소는 매핑이 뒤집은 것이 아니다 — 절점을 모두 옮긴 요소 하나를 뒤집어 넣어도 수가 그대로다
        flat, kw, hit = open(os.path.join(d, "g_flat_fine.k"), encoding="utf-8").read().split("\n"), "", 0
        for i, l in enumerate(flat):
            if l[:1] == "*":
                kw = l.strip()
            elif kw == "*ELEMENT_SOLID" and not hit and l[:1] != "$" and l.strip():
                e = [int(l[k:k + 8]) for k in range(0, 80, 8)]
                if all(a[n] != b[n] for n in e[2:]):
                    flat[i], hit = "".join("%8d" % v for v in e[:2] + e[6:] + e[2:6]), e[0]
        with open(os.path.join(d, "inv.k"), "w", encoding="utf-8") as f:
            f.write("\n".join(flat))
        w2 = said(run("shellmap", "top.k", "inv.k", "o3.k")[1])
        neg3 = re.search(r"Negative Jacobian elements: (\d+)", run("info", "o3.k")[1])
        check("A 평판에서 이미 뒤집힌 요소(EID %d)는 세지 않는다" % hit, hit and neg and neg3 and int(neg3.group(1)) == int(neg.group(1)) + 1 and len(w2) == 1 and
              w2[0].split("ShellMapper")[1] == w[0].split("ShellMapper")[1], (w2, neg3 and neg3.group(1)))
        with open(os.path.join(d, "r.yaml"), "w") as f:
            f.write("base_model: g_flat.k\noutput: r\noperations:\n  - type: replace\n    target_pid: 1\n    detail_flat: g_flat_fine.k\n    shell_bent: top.k\n")
        rc, log = run("assemble", "r.yaml")
        check("A assemble replace — 같은 수의 한 줄", w and [x.split("ShellMapper")[1] for x in said(log)] == [w[0].split("ShellMapper")[1]], (rc, log))
        for n in ("arc_shell.k", "arc_flat.k"):
            shutil.copy(os.path.join(EX, n), d)
        rc, log = run("shellmap", "arc_shell.k", "arc_flat.k", "o2.k")
        check("B 모두 옮긴 덱 — 그 글이 없고 끝줄은 전체 수다", rc == 0 and not said(log) and done(log) == [str(len(nodes(os.path.join(d, "arc_flat.k"), 10)))], (rc, log))
        # C 삼각형으로 가른 같은 셸 — N4 를 N3 으로 적든 0 으로 적든 산출이 같다(전엔 0 으로 적은 셸을 말없이 버려 이웃한 절점을 못 옮겼다)
        shell, kw = {True: [], False: []}, ""
        for l in open(os.path.join(d, "arc_shell.k"), encoding="utf-8").read().split("\n"):
            if l[:1] == "*":
                kw = l.strip()
            if kw == "*ELEMENT_SHELL" and l[:1] not in ("*", "$") and l.strip():
                eid, pid, a1, a2, a3, a4 = (int(v) for v in l.split()[:6])
                for zero, rows in shell.items():
                    rows += ["".join("%10d" % v for v in (2 * eid + k, pid, *t, 0 if zero else t[2])) for k, t in enumerate(((a1, a2, a3), (a1, a3, a4)))]
            else:
                for rows in shell.values():
                    rows.append(l)
        got = {}
        for zero, rows in shell.items():
            with open(os.path.join(d, "tri.k"), "w", encoding="utf-8") as f:
                f.write("\n".join(rows))
            rc, log = run("shellmap", "tri.k", "arc_flat.k", "o4.k")
            got[zero] = (rc, done(log), len(said(log)), nodes(os.path.join(d, "o4.k")) if rc == 0 else log[-400:])
        check("C 삼각형 셸 — N4 를 0 으로 적어도 N3 으로 적은 것과 산출이 같고 절점을 모두 옮긴다", got[True] == got[False] and got[False][:3] == (0, done(log), 0) and
              done(log) == [str(len(nodes(os.path.join(d, "arc_flat.k"), 10)))], {k: v[:3] for k, v in got.items()})
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s" % ("FAILED %d" % len(FAILS) if FAILS else "ALL PASS"))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
