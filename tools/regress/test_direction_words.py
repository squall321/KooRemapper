#!/usr/bin/env python3
# offset 의 offset_direction · prestress_mode 와 cnrb2solid 의 axis_direction 이 모르는 낱말을 기본값으로 돌리지 않고 멈추는지 재는 회귀 시험
"""방향 · 모드 낱말 — 모르는 낱말은 종료 코드 1 (2026-12-24).

왜 이 시험이 있나.

  offset 의 `offset_direction:` 에 모르는 낱말(`zz` · `up`)이나 부호를 뺀 `x` 를 적으면 말없이 +z 로 돋웠다(rc 0) — `x` 를 적은 사람은 z 로 자란 층을 받았다.
  `prestress_mode: dual` 은 버려져 보통 층이 됐고, cnrb2solid 의 `axis_direction: zz` 는 auto 로 돌았다.

무엇을 보나 — 단독 명령과 assemble 이 같다.
  1. 받는 낱말은 저마다 그쪽으로 돋운다(새 절점 자리로 잰다). `normal` 은 `+normal` 과 같고, 안 적거나 비우면 `+normal` 이다(비우면 예전엔 +z).
  2. 부호를 뺀 축은 rc 1 · 산출 없음 · 「+x 또는 -x 로 적는다」. 그 밖의 모르는 낱말은 rc 1 · 받는 낱말 목록.
  3. prestress_mode 는 비우면 보통 층 · dual_offset 은 초기 응력의 식이 정해질 때까지 rc 1(2026-12-27) · 그 밖도 rc 1 · axis_direction 은 auto · x · y · z.

usage: test_direction_words.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
HERE = os.path.dirname(os.path.abspath(__file__))
BOLT = os.path.join(HERE, "..", "..", "examples", "cnrb2solid", "bolt_simple.k")


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def deck(shell, down=False):
    """한 변 1 인 육면체 하나, 또는 z = 0 의 사각 셸 하나(법선 +z · down 이면 -z)"""
    pts = [(0, 0), (0, 1), (1, 1), (1, 0)] if down else [(0, 0), (1, 0), (1, 1), (0, 1)]
    o = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (1 + i + 4 * k, x, y, k) for k in ((0,) if shell else (0, 1)) for i, (x, y) in enumerate(pts)]
    o += ["*ELEMENT_SHELL" if shell else "*ELEMENT_SOLID", "".join("%8d" % x for x in [1, 1] + list(range(1, 5 if shell else 9)))]
    o += ["*PART", "p", "%10d%10d%10d" % (1, 1, 1)] + (["*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f" % 0.1] if shell else ["*SECTION_SOLID", "%10d%10d" % (1, 1)])
    return "\n".join(o + ["*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.85e-9", "2.1e5", "0.3"), "*END"]) + "\n"


def fresh(text, last):
    """번호가 last 를 넘는 절점의 자리"""
    out, on = [], False
    for l in text.split("\n"):
        if l[:1] == "*":
            on = l.split()[0] == "*NODE"
        elif on and l[:1] != "$" and l.strip() and int(l[:8]) > last:
            out.append(tuple(round(float(l[8 + 16 * k:24 + 16 * k]), 6) for k in range(3)))
    return out


OFF = "source_pid: 1\nthickness: 0.5\nelement_type: solid\nconnection_mode: tied\nnew_pid: 9\nmaterial_card: |\n  *MAT_ELASTIC\n       @MID@       1.0     10000       0.3\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="dirw_")
    for name, text in (("box.k", deck(False)), ("shell.k", deck(True)), ("down.k", deck(True, True))):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)
    shutil.copy(BOLT, os.path.join(d, "bolt.k"))

    def go(op, body, model, alone):
        """rc · 산출 덱 글(없으면 None) · [ERROR] 줄들"""
        for f in ("o", "o.k", "o.dynain"):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        mat = "material:\n  E: 10000.0\n  nu: 0.3\n" if op == "offset" else ""
        y = "model: %s\noutput: o.k\n" % model + mat + body if alone else "base_model: %s\noutput: o\n" % model + mat + "operations:\n  - type: %s\n" % op + "".join("    " + l + "\n" for l in body.splitlines())
        with open(os.path.join(d, "c.yaml"), "w") as f:
            f.write(y)
        r = subprocess.run([b, op if alone else "assemble", "c.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        made = os.path.join(d, "o.k")
        text = open(made, errors="replace").read() if os.path.exists(made) else None
        return r.returncode, text, " ".join(l for l in (r.stdout + r.stderr).splitlines() if "[ERROR]" in l)

    try:
        for alone in (True, False):
            how = "단독" if alone else "assemble"
            bad = []
            for ax in range(3):
                for sign, at in (("+", 1.5), ("-", -0.5)):
                    w = sign + "xyz"[ax]
                    rc, text, e = go("offset", OFF + "offset_direction: %s\n" % w, "box.k", alone)
                    new = fresh(text, 8) if rc == 0 else []
                    if rc or len(new) != 4 or {p[ax] for p in new} != {at}:
                        bad.append((w, rc, new, e))
            check("offset_direction ±x · ±y · ±z — 그쪽 면만 그쪽으로 돋운다 [%s]" % how, not bad, bad[:2])
            res = {w: go("offset", OFF + ("offset_direction: %s\n" % w if w else ""), "shell.k", alone) for w in ("+normal", "normal", "-normal", "both", "")}
            z = {w: sorted({p[2] for p in fresh(r[1] or "", 4)}) for w, r in res.items()}
            check("offset_direction +normal · normal · -normal · both · 안 적음 [%s]" % how,
                  all(r[0] == 0 for r in res.values()) and z["+normal"] == z["normal"] == z[""] == [0.5] and z["-normal"] == [-0.5] and z["both"] == [-0.25, 0.25], (z, [r[2] for r in res.values()]))
            r = [go("offset", OFF + y, "down.k", alone) for y in ("", "offset_direction:\n", "offset_direction: \"\"\n")]
            z = [{p[2] for p in fresh(x[1] or "", 4)} for x in r]
            check("★offset_direction 의 값을 비우면 안 적은 것(+normal) — 법선이 -z 인 셸 [%s]" % how, z == [{-0.5}] * 3, (z, [x[2] for x in r]))
            bad = []
            for w in ("x", "y", "z", "X"):
                rc, text, e = go("offset", OFF + "offset_direction: %s\n" % w, "box.k", alone)
                low = w.lower()
                if rc != 1 or text is not None or "offset_direction: %s" % w not in e or "+%s 또는 -%s" % (low, low) not in e:
                    bad.append((w, rc, text is not None, e))
            check("★부호를 뺀 축(x · y · z)은 rc 1 · 산출 없음 · 「+x 또는 -x」 [%s]" % how, not bad, bad[:2])
            bad = []
            for w in ("zz", "up", "+w", "outward", "+-x", "local_normal", "0"):
                rc, text, e = go("offset", OFF + "offset_direction: %s\n" % w, "shell.k", alone)
                if rc != 1 or text is not None or "'%s'" % w not in e or "+normal, -normal, both, +x, -x, +y, -y, +z, -z" not in e:
                    bad.append((w, rc, text is not None, e))
            check("★offset_direction 의 모르는 낱말은 rc 1 · 산출 없음 · 받는 낱말 목록 [%s]" % how, not bad, bad[:2])
            # 다층(material_cards)도 같은 문을 지난다
            two = OFF[:OFF.index("material_card:")] + "offset_direction: %s\nmaterial_cards:\n" + 2 * "  - |\n    *MAT_ELASTIC\n         @MID@       1.0     10000       0.3\n"
            rc, text, e = go("offset", two % "+z", "shell.k", alone)
            rc2, text2, e2 = go("offset", two % "z", "shell.k", alone)
            check("★material_cards 두 층 — +z 는 짓고 z 는 rc 1 [%s]" % how, rc == 0 and len(fresh(text, 4)) == 8 and rc2 == 1 and text2 is None and "+z 또는 -z" in e2, (rc, e, rc2, text2 is not None, e2))

            dual = "inner_offset: -0.2\nouter_offset: 0.5\n"
            plain = go("offset", OFF, "shell.k", alone)
            bad = []
            for w in ("dual", "dualoffset", "none", "DUAL_OFFSET"):
                rc, text, e = go("offset", OFF + "prestress_mode: %s\n" % w + dual, "shell.k", alone)
                if rc != 1 or text is not None or "'%s'" % w not in e or "unsupported prestress_mode" not in e:
                    bad.append((w, rc, text is not None, e))
            check("★prestress_mode 의 모르는 낱말은 rc 1 · 산출 없음 · 그 낱말을 말한다 [%s]" % how, not bad, bad[:2])
            r1, r2 = go("offset", OFF + "prestress_mode: \"\"\n", "shell.k", alone), go("offset", OFF + "prestress_mode: dual_offset\n" + dual, "shell.k", alone)
            body = lambda t: [l for l in (t or "").split("\n") if l[:1] != "$"]
            check("★prestress_mode — 비우면 보통 층 · dual_offset 은 rc 1 · 산출 없음 [%s]" % how, r1[0] == 0 and body(r1[1]) == body(plain[1]) and r2[0] == 1 and r2[1] is None and "지금 쓸 수 없다" in r2[2], (r1[0], r2[0], r1[2], r2[2]))

            res = {w: go("cnrb2solid", "axis_direction: %s\n" % w if w else "z_tolerance: 0.1\n", "bolt.k", alone) for w in ("auto", "z", "x", "y", "")}
            solids = {w: (r[1] or "").count("*ELEMENT_SOLID") for w, r in res.items()}
            check("cnrb2solid axis_direction — auto · z · 안 적음은 같은 볼트(구멍 축이 z) · x · y 도 받는 낱말 [%s]" % how,
                  all(r[0] == 0 for r in res.values()) and solids["auto"] and body(res["auto"][1]) == body(res["z"][1]) == body(res[""][1]) != body(res["x"][1]), (solids, [r[2] for r in res.values()]))
            blank = go("cnrb2solid", "axis_direction:\nz_tolerance: 0.1\n", "bolt.k", alone)
            check("cnrb2solid axis_direction 의 값을 비우면 auto [%s]" % how, blank[0] == 0 and body(blank[1]) == body(res["auto"][1]), (blank[0], blank[2]))
            bad = []
            for w in ("zz", "+z", "Z", "pca"):
                rc, text, e = go("cnrb2solid", "axis_direction: %s\n" % w, "bolt.k", alone)
                if rc != 1 or text is not None or "'%s'" % w not in e or "auto, x, y, z" not in e:
                    bad.append((w, rc, text is not None, e))
            check("★cnrb2solid axis_direction 의 모르는 낱말은 rc 1 · 산출 없음 · 받는 낱말 목록 [%s]" % how, not bad, bad[:2])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d FAIL / %d" % (len(FAILS), N[0]) if FAILS else "\nALL PASS — %d 항" % N[0])
    for f in FAILS:
        print("FAIL: " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
