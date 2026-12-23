#!/usr/bin/env python3
# 초기 응력을 내는 단계가 재질을 인클루드 · 앞 단계의 블록에서도 읽고, 못 찾으면 종료 코드 1 로 멈추는지 보는 회귀
"""assemble 의 squeeze · bend · indent · replace(prestress) · formstrain 과 단독 squeeze 가 파트의 재질을 찾는 규칙(2026-12-23).

예전엔 주 덱의 *MAT 만 보아, 재질이 인클루드에 있으면 초기 응력을 말없이 빼고 rc 0 이었다(단독 squeeze 는 덱에 재질이 하나도 없을 때만 rc 1).
  1. 재질이(또는 *PART 째) 인클루드에 있으면 읽는다 — 주 덱에 있을 때와 같은 초기 응력.
  2. 어디에도 없거나 값을 읽지 않는 종류면 rc 1 · op · PID · MID · 「material:」 안내 · 산출 없음.
  3. 맨 위 material: 이 있으면 그것 · indent stress: false 와 단독 squeeze strain_mode 는 재질이 필요 없다.
  4. 같은 실행의 앞 단계가 지은 파트(restack)와 바꾼 재질(matswap)도 두 걸음과 같다.
  5. bend 의 여러 파트는 저마다 제 재질 — 하나라도 못 찾으면 rc 1.
  6. replace 의 prestress — 인클루드의 재질을 쓰고, 셀 재질이 어디에도 없으면 rc 1.
  7. 단독 squeeze — 인클루드의 재질을 읽고, 덱에 다른 재질이 있어도 그 파트의 것을 못 찾으면 rc 1.
  8. *MAT_PLASTIC_KINEMATIC(003) · *MAT_ORIENTED_CRACK(017)은 카드 1 의 E · PR 자리가 *MAT_ELASTIC 과 같은 등방 재질이라 그 값으로 센다(Vol II) — 같은 E · PR 의
     *MAT_ELASTIC 과 같은 응력이다. PR 자리에 다른 값이 오는 종류(*MAT_ELASTIC_PERI)는 rc 1 그대로. formstrain 이 읽는 종류는 그대로.
  9. 단독 prestress — 7 과 같다. 예전엔 인클루드의 재질을 안 읽고 0 응력을 썼다([WARN] · rc 0). 닫힘에 *MAT 가 하나도 없을 때만 변형률 CSV 다. map 의 고리도 같다.
사용: python3 -B tools/regress/test_stress_material_lookup.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_results_on_removed_elements as T   # noqa: E402 — 그 시험의 덱 · 단계 글 그대로

FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:900]))


def stress(path):
    """초기 응력 묶음의 데이터 줄 — 곁의 dynain 이나 덱 안에서"""
    out, on = [], False
    for p in (path, path[:-2] + ".dynain"):
        if os.path.exists(p):
            for l in open(p, errors="replace"):
                if l[:1] == "*":
                    on = l.startswith("*INITIAL_STRESS")
                elif on and l[:1] != "$":
                    out.append(l.rstrip())
    return out


BOXES = {1: ((0, 0, 0), (4, 4, 2), 1.0), 2: ((20, 0, 0), (2, 2, 2), 1.0)}


def el(mid, e=2.1e5):
    return "*MAT_ELASTIC\n" + T.g(mid, 7.85e-9, e, 0.3) + "\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="smat_")

    def write(name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def go(cmd, yaml, out="o"):
        for f in (out + ".k", out + ".dynain"):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        write(out + ".yaml", yaml)
        r = subprocess.run([b] + cmd + ([out + ".yaml"] if cmd == ["assemble"] else ["o.yaml", out]), cwd=d, capture_output=True, text=True,
                           errors="replace", timeout=120)
        log = r.stdout + r.stderr
        made = [f for f in (out + ".k", out + ".dynain") if os.path.exists(os.path.join(d, f))]
        return r.returncode, log, made, stress(os.path.join(d, out + ".k")) if r.returncode == 0 else []

    def asm(ops, base="m.k", out="o", mat=""):
        return go(["assemble"], "base_model: %s\noutput: %s\n%soperations:\n%s" % (base, out, mat, ops), out)

    def err(log):
        return " ".join(l for l in log.splitlines() if "[ERROR]" in l)

    base = T.deck(BOXES, plate=3)
    m1 = el(1)
    i = base.index("*MAT_PIECEWISE")
    m3 = base[i:base.index("*PART", i)]
    p1 = "*PART\np1\n" + T.g(1, 1, 1) + "\n*SECTION_SOLID\n" + T.g(1, 1) + "\n"
    p3 = base[base.index("*PART\nplate"):i]
    assert m1 in base and p1 in base
    peri = "".join("*MAT_ELASTIC_PERI\n" + T.g(m, 7.85e-9, 2.1e5, 0.3, 200.0, 0.0, 0.0) + "\n" for m in (1, 3))   # 넷째 칸은 GT(파괴 에너지)다 — PR 이 없다
    same = {"*MAT_PLASTIC_KINEMATIC": 1, "*MAT_003": 1, "*MAT_PLASTIC_KINEMATIC_TITLE": 1, "*MAT_ORIENTED_CRACK": 0, "*MAT_017_TITLE": 0}   # 키워드 → Card 2 를 적나
    bare = base.replace(m1, "").replace(m3, "")
    inc = "*INCLUDE\ninc.k\n*END"
    write("m.k", base)
    write("inc.k", "*KEYWORD\n" + m1 + m3 + "*END\n")
    write("incp.k", "*KEYWORD\n" + p1 + m1 + p3 + m3 + "*END\n")
    write("mi.k", bare.replace("*END", inc))
    write("mp.k", bare.replace(p1, "").replace("*END", inc.replace("inc.k", "incp.k")))
    write("none.k", bare)
    write("peri.k", bare.replace("*END", peri + "*END"))
    for i, (kw, two) in enumerate(same.items()):
        card = "".join(kw + "\n" + ("t%d\n" % m if kw.endswith("_TITLE") else "") + T.g(m, 7.85e-9, 2.1e5, 0.3, 200.0, 100.0, 0.0) + "\n" + "\n" * two for m in (1, 3))
        write("same%d.k" % i, bare.replace("*END", card + "*END"))
    stack = "*MAT_PLASTIC_KINEMATIC\n" + "".join(T.g(m, 7.85e-9, e, 0.3, 200.0, 100.0, 0.0) + "\n" + T.g(0.0, 0.0) + "\n" for m, e in ((9, 1.0), (1, 2.1e5), (3, 2.1e5)))
    write("stack.k", bare.replace("*END", inc.replace("inc.k", "stackmat.k")))
    write("stackmat.k", "*KEYWORD\n" + stack + "*END\n")
    write("w.dat", "\n".join(" ".join(str((i - 2) ** 2 * 100) for i in range(5)) for _ in range(5)) + "\n")
    ops = {k: T.STRESS[k] for k in ("squeeze", "bend", "indent")}
    ops["bend(deform)"] = ops["bend"].replace("mode: stress", "mode: deform")
    yaml_mat = "material:\n  E: 100000.0\n  nu: 0.3\n"
    try:
        for name, y in ops.items():
            op = name.split("(")[0]
            rc0, l0, _, want = asm(y)
            for what, deck in (("*MAT 가 인클루드에", "mi.k"), ("*PART 째 인클루드에", "mp.k")):
                rc, log, _, got = asm(y, deck)
                check("%s — %s 있으면 읽는다(주 덱에 있을 때와 같은 응력)" % (name, what), rc == rc0 == 0 and got == want and got, (rc, len(got), len(want), log[-300:]))
            rc, log, made, _ = asm(y, "none.k")
            e = err(log)
            check("%s — 재질이 어디에도 없으면 rc 1 · PID · MID · material: 안내 · 산출 없음" % name,
                  rc == 1 and not made and op + ":" in e and "PID 1" in e and "MID 1" in e and "`material:`" in e and "출력 파일을 쓰지 않았습니다" in e, (rc, made, log[-400:]))
            rc, log, made, _ = asm(y, "peri.k")
            check("%s — 값을 읽지 않는 종류면 rc 1 · 그 키워드를 말한다" % name, rc == 1 and not made and "*MAT_ELASTIC_PERI" in err(log), (rc, made, log[-400:]))
            bad = []
            for i, kw in enumerate(same):
                rc, log, _, got = asm(y, "same%d.k" % i)
                if rc != 0 or got != want or not got:
                    bad.append((kw, rc, len(got), got[1:2], want[1:2], log[-200:]))
            check("★%s — E · PR 자리가 같은 종류 %d 꼴은 *MAT_ELASTIC 과 같은 응력" % (name, len(same)), not bad, bad)
            rc, log, _, got = asm(y, "stack.k")
            check("★%s — 인클루드의 *MAT_003 한 키워드 아래 쌓인 둘째 재질도" % name, rc == 0 and got == want and got, (rc, len(got), log[-300:]))
            rc, log, _, got = asm(y, "none.k", mat=yaml_mat)
            rc2, _, _, main = asm(y, mat=yaml_mat)
            check("%s — 맨 위 material: 이 있으면 그것(덱에 재질이 없어도)" % name, rc == rc2 == 0 and got == main and got and got != want, (rc, rc2, len(got), log[-300:]))
        rc, log, _, got = asm(ops["indent"].replace("stress: true", "stress: false"), "none.k")
        check("indent stress: false — 재질이 필요 없다(rc 0 · 응력 없음)", rc == 0 and not got, (rc, len(got), log[-300:]))

        # formstrain — 건너뛰는 규칙(MAT_024 · SIGY)은 그대로 · 인클루드의 재질을 읽고 · 못 찾은 까닭을 말한다
        y = T.STRESS["formstrain"]
        rc0, _, _, want = asm(y)
        rc, log, _, got = asm(y, "mi.k")
        check("formstrain — 인클루드의 *MAT_024 를 읽는다(주 덱에 있을 때와 같다)", rc == rc0 == 0 and got == want and got, (rc, len(got), len(want), log[-300:]))
        for what, yy in (("target_pid", y), ("모든 파트", y.replace("    target_pid: 3\n", ""))):
            rc, log, _, got = asm(yy, "none.k")
            w = [l for l in log.splitlines() if "[WARN]" in l and "PID 3" in l and "MID 3" in l]
            check("formstrain(%s) — 재질이 없으면 까닭을 [WARN] 으로 말하고 건너뛴다(rc 0)" % what, rc == 0 and not got and len(w) == 1, (rc, len(got), log[-400:]))

        for what, yy in (("target_pid", y), ("모든 파트", y.replace("    target_pid: 3\n", ""))):
            rc, log, _, got = asm(yy, "same0.k")
            w = [l for l in log.splitlines() if "[WARN]" in l and "PID 3" in l and "*MAT_PLASTIC_KINEMATIC" in l]
            check("formstrain(%s) — 읽는 재질 종류는 그대로다(003 은 까닭을 말하고 건너뛴다)" % what, rc == 0 and not got and len(w) == 1, (rc, len(got), log[-400:]))

        # 같은 실행의 앞 단계가 지은 파트 · 바꾼 재질
        write("steel.k", "*KEYWORD\n*MAT_ELASTIC\n" + T.g(1, 7.85e-9, 50000.0, 0.3) + "\n*END\n")
        pre = {"restack 이 지은 새 파트": (T.REMOVE["restack"].replace("210000", " 50000") % 1, 4),
               "matswap 이 바꾼 재질": ("  - type: matswap\n    target_pid: 1\n    bundle: steel.k\n    pid_refs: warn\n", 1)}
        for what, (y, pid) in pre.items():
            sq = T.STRESS["squeeze"].replace("target_pid: 1", "target_pid: %d" % pid)
            rc, log, _, got = asm(y + sq)
            rc1, l1, _, _ = asm(y, out="s1")
            rc2, l2, _, want = asm(sq, "s1.k", "s2")
            check("%s — 뒤의 squeeze 가 그 재질로 센다(두 걸음과 같다)" % what, rc == rc1 == rc2 == 0 and got == want and got, (rc, rc1, rc2, got[:2], want[:2], (log + l1 + l2)[-300:]))

        # bend 여러 파트 — 저마다 제 재질
        both = ops["bend"].replace("target_pid: 1", "target_pids: [1, 2]")
        two = base.replace(el(2), el(2, 70000.0)) if el(2) in base else None
        assert two
        write("two.k", two)
        write("two_missing.k", base.replace(el(2), ""))
        rc, log, _, got = asm(both, "two.k")
        parts = {}
        for pid in (1, 2):   # 한 파트씩 굽히면 상자가 달라 값이 다르다 — 그래서 재질을 바꾼 덱끼리 견준다
            write("half.k", base if pid == 1 else base.replace(el(1), el(1, 70000.0)).replace(el(2), el(2, 70000.0)))
            parts[pid] = asm(both, "half.k", "h")[3]
        want = parts[1][:64] + parts[2][64:]
        check("bend target_pids — 파트마다 제 재질의 E 로 센다", rc == 0 and len(got) == 80 and got == want, (rc, len(got), got[:2], got[-1:], want[-1:], log[-300:]))
        rc, log, made, _ = asm(both, "two_missing.k")
        check("bend target_pids — 한 파트의 재질이 없으면 rc 1(첫 파트의 재질로 대신하지 않는다)", rc == 1 and not made and "PID 2" in err(log) and "PID 1" not in err(log), (rc, made, log[-400:]))

        # replace prestress
        flat = T.deck({1: ((0, 0, 0), (8, 4, 2), 1.0)})
        write("bent.k", T.deck({}, plate=1))
        rp = (T.REMOVE["replace"] % 1).replace("prestress: false", "prestress: true")
        write("flat.k", flat)
        write("soft.k", base.replace(el(1), el(1, 50000.0)))
        write("soft_i.k", base.replace(el(1), "").replace("*END", "*INCLUDE\nsoftmat.k\n*END"))
        write("softmat.k", "*KEYWORD\n" + el(1, 50000.0) + "*END\n")
        rc0, l0, _, want = asm(rp, "soft.k")
        rc, log, _, got = asm(rp, "soft_i.k")
        check("replace prestress — 인클루드의 재질로 센다(상세 덱의 같은 번호 재질이 아니다)", rc == rc0 == 0 and got == want and got, (rc, rc0, got[:2], want[:2], (l0 + log)[-300:]))
        write("flat.k", flat.replace(el(1), ""))
        rc, log, made, _ = asm(rp, "none.k")
        check("replace prestress — 셀 재질이 어디에도 없으면 rc 1 · 산출 없음", rc == 1 and not made and "replace:" in err(log) and "`material:`" in err(log), (rc, made, log[-400:]))
        write("flat.k", flat.replace(el(1), el(9)))
        rc, log, made, _ = asm(rp, "none.k")
        check("replace prestress — 다른 번호의 재질만 있어도 rc 1(0 인 응력을 쓰지 않는다)", rc == 1 and not made, (rc, made, log[-400:]))
        rc, log, _, got = asm((T.REMOVE["replace"] % 1), "none.k")
        check("replace prestress: false — 재질이 필요 없다(rc 0)", rc == 0 and not got, (rc, len(got), log[-300:]))

        # 폭이 다른 인클루드는 읽지 않는다 — 그렇다고 말한다
        write("wide.k", "*KEYWORD LONG=Y\n*MAT_ELASTIC\n" + "".join("%20s" % x for x in (1, 7.85e-9, 2.1e5, 0.3)) + "\n*END\n")
        write("mw.k", bare.replace("*END", inc.replace("inc.k", "wide.k")))
        rc, log, made, _ = asm(ops["squeeze"], "mw.k")
        check("squeeze — 재질이 폭이 다른 인클루드에 있으면 rc 1 · 그 파일을 말한다", rc == 1 and not made and "wide.k" in err(log), (rc, made, log[-400:]))

        # 단독 squeeze
        def sq(deck, extra=""):
            write("o.yaml", "parts:\n  - pid: 1\n    eps_x: 0.1\n    eps_z: -0.2\n" + extra)
            for f in ("a.k", "a.dynain"):
                if os.path.exists(os.path.join(d, f)):
                    os.remove(os.path.join(d, f))
            r = subprocess.run([b, "squeeze", deck, "o.yaml", "a"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
            return r.returncode, r.stdout + r.stderr, [f for f in ("a.k", "a.dynain") if os.path.exists(os.path.join(d, f))], stress(os.path.join(d, "a.k")) if r.returncode == 0 else []

        rc0, l0, _, want = sq("m.k")
        for what, deck in (("*MAT 가", "mi.k"), ("*PART 째", "mp.k")):
            rc, log, _, got = sq(deck)
            check("단독 squeeze — %s 인클루드에 있으면 읽는다(주 덱에 있을 때와 같은 응력)" % what, rc == rc0 == 0 and got == want and got, (rc, rc0, len(got), len(want), (l0 + log)[-300:]))
        write("one_missing.k", base.replace(el(1), ""))
        rc, log, made, _ = sq("one_missing.k")
        check("단독 squeeze — 덱에 다른 재질이 있어도 그 파트의 것이 없으면 rc 1 · 산출 없음", rc == 1 and not made and "squeeze:" in err(log) and "PID 1" in err(log), (rc, made, log[-400:]))
        write("bare.k", bare.replace(el(2), ""))
        rc, log, made, _ = sq("bare.k")
        check("단독 squeeze — 재질이 하나도 없으면 예전 그대로 rc 1", rc == 1 and not made and "No material specified" in log, (rc, made, log[-300:]))
        rc, log, made, _ = sq("one_missing.k", "strain_mode: true\n")
        check("단독 squeeze strain_mode — 재질이 필요 없다(rc 0)", rc == 0 and len(made) == 2, (rc, made, log[-300:]))

        rc, log, _, got = sq("same0.k")
        check("★단독 squeeze — *MAT_PLASTIC_KINEMATIC 도 *MAT_ELASTIC 과 같은 응력", rc == 0 and got == want and got, (rc, len(got), log[-300:]))

        # 단독 prestress — 늘린 상자(솔리드 둘 · 셸 판 하나)
        def stretch(text):
            out, on = [], False
            for l in text.split("\n"):
                if l[:1] == "*":
                    on = l == "*NODE"
                elif on and l.strip():
                    l = l[:8] + "%16.8f" % (float(l[8:24]) * 1.01) + l[24:]
                out.append(l)
            return "\n".join(out)

        def pre(ref, *args):
            for f in ("p.dynain", "p.k", "p.csv"):
                if os.path.exists(os.path.join(d, f)):
                    os.remove(os.path.join(d, f))
            r = subprocess.run([b, "prestress", *args, ref, "def.k", "p.dynain"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
            made = [f for f in ("p.dynain", "p.k", "p.csv") if os.path.exists(os.path.join(d, f))]
            return r.returncode, r.stdout + r.stderr, made, stress(os.path.join(d, "p.k")) if r.returncode == 0 else []

        write("def.k", stretch(base))
        rc0, l0, _, want = pre("m.k")
        assert rc0 == 0 and want and max(abs(float(l[k:k + 10])) for l in want[1::2] for k in (0, 10, 20)) > 1000
        inc2 = "*KEYWORD\n" + m1 + el(2) + m3 + "*END\n"
        write("inc2.k", inc2)
        write("pi.k", bare.replace(el(2), "").replace("*END", inc.replace("inc.k", "inc2.k")))
        for what, deck in (("*MAT 가", "pi.k"), ("*PART 째", "mp.k"), ("한 파트의 *MAT 만", "mi.k")):
            rc, log, _, got = pre(deck)
            check("★단독 prestress — %s 인클루드에 있으면 읽는다(주 덱에 있을 때와 같은 응력)" % what, rc == 0 and got == want, (rc, len(got), len(want), log[-400:]))
        rc, log, _, got = pre("same0.k")
        check("★단독 prestress — *MAT_PLASTIC_KINEMATIC 도 *MAT_ELASTIC 과 같은 응력", rc == 0 and got == want, (rc, len(got), log[-400:]))
        for what, deck, says in (("한 파트의 재질이 없으면", "one_missing.k", "MID 1"), ("값을 읽지 않는 종류면", "peri.k", "*MAT_ELASTIC_PERI")):
            rc, log, made, _ = pre(deck)
            e = err(log)
            check("★단독 prestress — %s rc 1 · 산출 없음 · --E · --nu 안내" % what, rc == 1 and not made and "prestress:" in e and "PID 1" in e and says in e and "--E" in e and "`material:`" not in e, (rc, made, log[-500:]))
        write("nu0.k", base.replace(m1, "*MAT_ELASTIC\n" + T.g(1, 7.85e-9, 2.1e5, 0.0) + "\n"))
        rc, log, made, _ = pre("nu0.k")
        check("★단독 prestress — nu 가 0 이라 응력을 못 세면 rc 1(예전엔 0 응력)", rc == 1 and not made and "PID 1" in err(log) and "nu" in err(log), (rc, made, log[-400:]))
        write("away.k", bare.replace(el(2), "").replace("*END", "*INCLUDE\nnowhere.k\n*END"))
        rc, log, made, _ = pre("away.k")
        check("★단독 prestress — 못 찾은 인클루드가 있으면 재질이 없다고 단정하지 않는다(rc 1 · 그 파일을 말한다)", rc == 1 and not made and "nowhere.k" in err(log), (rc, made, log[-400:]))
        rc, log, made, _ = pre("bare.k")
        check("단독 prestress — *MAT 가 하나도 없으면 예전 그대로 변형률 CSV 만(rc 0)", rc == 0 and made == ["p.dynain"] and "*INITIAL" not in open(os.path.join(d, "p.dynain")).read(), (rc, made, log[-300:]))
        rc, log, made, got = pre("one_missing.k", "--E", "210000", "--nu", "0.3")
        check("단독 prestress --E --nu — 덱에 재질이 없어도 센다 · 「stress will be 0」 이라고 말하지 않는다", rc == 0 and got == want and "will be 0" not in log, (rc, len(got), log[-400:]))
        write("noshell.k", base.replace(m3, ""))
        rc, log, _, got = pre("noshell.k")
        check("단독 prestress — 응력을 세지 않는 셸 파트의 재질은 묻지 않는다", rc == 0 and got == want, (rc, len(got), log[-400:]))

        # map 의 고리 — 평판의 인클루드(임시 사본이 기준일 때도)
        r = subprocess.run([b, "generate", "--dim-i", "6", "--dim-j", "3", "arc", "demo"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        fine = open(os.path.join(d, "demo_flat_fine.k")).read()
        fpid = [int(fine.split("*ELEMENT_SOLID")[1].split("\n")[k].split()[1]) for k in range(1, 12) if fine.split("*ELEMENT_SOLID")[1].split("\n")[k][:1] not in "*$"][0]
        write("fm.k", fine.replace("*END", "*PART\nf\n" + T.g(fpid, 1, 1) + "\n" + el(1) + "*END") if "*PART" not in fine else fine.replace("*END", el(1) + "*END"))
        fm = open(os.path.join(d, "fm.k")).read()
        write("fi.k", fm.replace(el(1), "*INCLUDE\nfmat.k\n"))
        write("fmat.k", "*KEYWORD\n" + el(1) + "*END\n")
        write("fn.k", fm.replace(el(1), el(9)))

        os.makedirs(os.path.join(d, "sub"), exist_ok=True)

        def chain(flat, extra="", at=""):
            for f in (at + "c.k", at + "c.dynain"):
                if os.path.exists(os.path.join(d, f)):
                    os.remove(os.path.join(d, f))
            write("c.yaml", "bent: demo_bent.k\nflat: %s\noutput: %sc.k\n%sprestress:\n  enabled: true\n  output: %sc.dynain\n" % (flat, at, extra, at))
            r = subprocess.run([b, "map", "c.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
            return r.returncode, r.stdout + r.stderr, stress(os.path.join(d, at + "c.k")) if os.path.exists(os.path.join(d, at + "c.dynain")) else []

        for what, extra, at in (("평판이 기준", "", ""), ("뒤집은 임시 사본이 기준", "flip_x: true\n", ""), ("임시 사본이 평판과 다른 폴더에 — 인클루드는 평판의 자리에서", "flip_x: true\n", "sub/")):
            rc0, l0, want2 = chain("fm.k", extra, at)
            rc, log, got = chain("fi.k", extra, at)
            check("★map 고리(%s) — 평판의 인클루드에 있는 재질을 읽는다" % what, r.returncode == rc0 == rc == 0 and got == want2 and got, (rc0, rc, len(got), len(want2), (l0 + log)[-400:]))
        rc, log, got = chain("fn.k")
        check("★map 고리 — 파트의 재질이 없으면 rc 1 · `prestress:` 아래 E · nu 안내 · dynain 없음", rc == 1 and not got and "`prestress:`" in err(log), (rc, len(got), log[-400:]))

        # LONG(20 칸) 덱 — 맨 앞 BOM 이 폭 읽기를 막지 않는다 · 앞 단계가 더한 블록은 표준 폭이다
        g = lambda *v: "".join("%20s" % x for x in v)
        co = [(x, y, z) for z in (0, 1, 2) for y in (0, 1) for x in (0, 1)]
        long = "\n".join(["*KEYWORD LONG=Y", "*NODE"] + ["%20d%20.6f%20.6f%20.6f" % (i + 1, *p) for i, p in enumerate(co)] + ["*ELEMENT_SOLID"] +
                         [r for k in (0, 4) for r in (g(1 + k // 4, 1), g(*(n + k for n in (1, 2, 4, 3, 5, 6, 8, 7))))] +
                         ["*SECTION_SOLID", g(1, 1), "*PART", "p", g(1, 1, 1), "*MAT_ELASTIC", g(1, 7.85e-9, 2.1e5, 0.3), "*END"]) + "\n"
        write("long.k", long)
        write("bom.k", "\ufeff" + long)
        rc0, l0, _, want = sq("long.k")
        rc, log, _, got = sq("bom.k")
        check("단독 squeeze — BOM 이 붙은 LONG 덱도 재질을 읽는다(BOM 없는 것과 같다)", rc == rc0 == 0 and got == want and got, (rc, rc0, (l0 + log)[-400:]))
        rc, log, made, _ = asm(T.REMOVE["restack"] % 1 + T.STRESS["squeeze"].replace("target_pid: 1", "target_pid: 2"), "long.k")
        check("LONG 덱의 restack → squeeze — 새 파트의 재질은 읽고, 멈추는 까닭은 LONG 덱에 요소를 못 더하는 것", rc == 1 and not made and "재질을 찾지 못했다" not in log and "long" in err(log), (rc, made, log[-400:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if FAILS:
        print("\nFAIL %d / %d" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  -", f)
        return 1
    print("\nALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
