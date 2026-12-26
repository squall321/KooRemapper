#!/usr/bin/env python3
# squeeze swelling 이 온도를 0 에서 1 로 올리는 하중과 곡선을 함께 쓰는지 — swelling_time · 덱의 ENDTIM · 이미 있는 온도 하중 · 열 해석 덱 · 곡선 번호 · 재질 없는 덱 · eps 와 함께 적은 것
"""**squeeze 의 swelling 이 실제로 부풀게** (2026-12-23 · 사용자 결정).

팽창은 온도가 바뀐 만큼만 생기고(Vol_II 2-140) 구조 해석은 `*INITIAL_TEMPERATURE` 를 읽지 않는다(Vol_I 28-115). 예전 산출은 처음 온도 1 도만
적어 부풀지 않았다(종료 코드 0). 이제 `*LOAD_THERMAL_VARIABLE_NODE`(T = TB + TS · f(t), Vol_I 33-174)와 0 → 1 곡선을 쓴다. 올리는 시간은
`swelling_time`, 없으면 덱의 해석 종료 시간이다. 둘 다 없으면 예전 산출에 [WARN].

G(2026-12-26) — 팽창은 재질을 묻지 않는다고 글이 말하는데, 주 덱에 *MAT 이 하나도 없으면(인클루드에 있어도) rc 1 이었다. 한 파트에 swelling 과 eps 를 함께 적으면
eps 를 말없이 버렸다(rc 0) — 이제 하나만 적으라고 멈춘다.

usage: test_squeeze_swelling_load.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-110s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def blocks(text, kw):
    out, on = [], False
    for l in (text or "").splitlines():
        if l[:1] == "*":
            on = l.split()[0] == kw
            if on:
                out.append([])
        elif on and l[:1] != "$":
            out[-1].append(l)
    return out


def deck(*extra, long=False, endtim=None):
    """PID 5 · 6 이 면 하나를 나누는 두 요소"""
    w = (lambda *v: "".join("%20s" % x for x in v)) if long else (lambda *v: "".join("%10s" % x for x in v))
    pts = [(x, y, z) for z in (0, 1, 2) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    o = ["*KEYWORD LONG=Y" if long else "*KEYWORD"] + list(extra)
    if endtim is not None:
        o += ["*CONTROL_TERMINATION", w(endtim)]
    o += ["*NODE"] + [("%20d%20.6f%20.6f%20.6f" if long else "%8d%16.6f%16.6f%16.6f") % ((i + 1,) + p) for i, p in enumerate(pts)] + ["*ELEMENT_SOLID"]
    for e, p in ((1, 5), (2, 6)):
        n = [4 * (e - 1) + i for i in range(1, 9)]
        o += [w(e, p), w(*n)] if long else ["%8d%8d" % (e, p) + "".join("%8d" % x for x in n)]
    for p in (5, 6):
        o += ["*PART", "P", w(p, 1, 1)]
    return "\n".join(o + ["*SECTION_SOLID", w(1, 1), "*MAT_ELASTIC", w(1, "1e-9", 1000.0, 0.3), "*END"]) + "\n"


FAR = 1e10   # 곡선은 범위 밖에서 0 이다(Vol_I 17-100) — 해석이 끝날 때를 몰라도 그 안에 있게 멀리 둔다
SW = "parts:\n  - pid: 5\n    swelling: 0.05\n"
CURVE = ["*DEFINE_CURVE", "%10d" % 7, "%20s%20s" % (0, 0), "%20s%20s" % (1, 1)]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="sql_")

    def run(m, y, **files):
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        for n, t in dict(files, m_k=m, s_yaml=y).items():
            open(os.path.join(d, n.replace("_k", ".k").replace("_yaml", ".yaml")), "w", encoding="utf-8").write(t)
        p = subprocess.run([b, "squeeze", "m.k", "s.yaml", "o"], capture_output=True, text=True, timeout=120, cwd=d, encoding="utf-8", errors="replace")
        made = os.path.join(d, "o.k")
        return p.returncode, p.stdout + p.stderr, open(made, encoding="utf-8").read() if os.path.exists(made) else None

    def ramp(t, w=10):
        """(곡선 번호, 점들, 절점 → (TS, TB, LCID)) — 하중이 없으면 None"""
        ld = blocks(t, "*LOAD_THERMAL_VARIABLE_NODE")
        if len(ld) != 1:
            return None
        rows = [[l[i:i + w].strip() for i in range(0, 4 * w, w)] for l in ld[0]]
        lc = int(rows[0][3])
        cv = [c for c in blocks(t, "*DEFINE_CURVE") if c[0][:w].strip() == str(lc)]
        pts = [tuple(float(x) for x in (l[:20], l[20:40])) for l in cv[0][1:]] if len(cv) == 1 else None
        return lc, pts, [(int(r[0]), float(r[1]), float(r[2] or 0), int(r[3])) for r in rows]

    warned = lambda out: [l for l in out.splitlines() if "[WARN]" in l and "swelling" in l]
    try:
        rc, out, t = run(deck(), SW + "swelling_time: 0.5\n")
        r = ramp(t)
        check("A swelling_time 0.5 — 곡선 (0,0) (0.5,1) (1e10,1) · 그 파트의 절점 여덟에 TS 1 · TB 0 하나씩",
              rc == 0 and r and r[1] == [(0, 0), (0.5, 1), (FAR, 1)] and r[2] == [(n, 1.0, 0.0, r[0]) for n in range(1, 9)], (rc, r, out[-300:]))
        check("A 처음 온도 카드는 쓰지 않는다(곡선과 어긋난다) · 부풀지 않는다는 [WARN] 도 없다", rc == 0 and "*INITIAL_TEMPERATURE" not in t and not warned(out), (warned(out), t[-900:]))
        check("A *MAT_ADD_THERMAL_EXPANSION 은 그대로(PID 5 · LCID 0 · 0.05)", blocks(t, "*MAT_ADD_THERMAL_EXPANSION")[0][0].split()[:3] == ["5", "0", "0.05"], t[-900:])
        p = subprocess.run([b, "info", "o.k", "--strict"], capture_output=True, text=True, timeout=60, cwd=d)
        check("A 산출이 info --strict 를 지난다(가리키는 곡선 · 절점이 있다)", p.returncode == 0, p.stdout[-500:])

        rc, out, t = run(deck(endtim="2.5"), SW)
        r = ramp(t)
        check("B 칸이 없으면 덱의 ENDTIM 2.5 까지 올린다 · 끝 뒤에도 1", rc == 0 and r and r[1] == [(0, 0), (2.5, 1), (FAR, 1)], (rc, r, out[-300:]))
        rc, out, t = run(deck(endtim="100."), SW + "swelling_time: 0.5\n")
        r = ramp(t)
        check("B 둘 다 있으면 swelling_time · 그 뒤로는 1 을 붙든다", rc == 0 and r and r[1] == [(0, 0), (0.5, 1), (FAR, 1)], (rc, r))
        rc, out, t = run(deck("*INCLUDE", "c.k"), SW, c_k="*KEYWORD\n*CONTROL_TERMINATION\n%10s\n*END\n" % "3.0")
        r = ramp(t)
        check("B ENDTIM 이 인클루드에 있어도 읽는다", rc == 0 and r and r[1][1] == (3, 1), (rc, r, out[-300:]))
        rc, out, t = run(deck(endtim="2.5"), SW + "relax:\n  endtime: 4.0\n")
        r = ramp(t)
        check("B relax.endtime 이 ENDTIM 을 바꾸면 그 값", rc == 0 and r and r[1][1] == (4, 1), (rc, r))

        # ENDTIM 을 못 읽는 덱도 해석 내내 1 — 예전엔 10 × swelling_time 에서 곡선이 끝나 그 뒤 온도가 0 이 되었다(rc 0 · 말없이 · 12-24 검토)
        for name, m in (("매개변수", deck("*PARAMETER", "R%9s%10s" % ("tend", "100."), endtim="&tend")), ("0(ENDCYC 만)", deck(endtim="0.0")), ("카드가 없는 조각", deck())):
            rc, out, t = run(m, SW + "swelling_time: 0.01\n")
            r = ramp(t)
            check("B ENDTIM 이 %s 이어도 swelling_time 뒤로 끝까지 1" % name, rc == 0 and r and r[1] == [(0, 0), (0.01, 1), (FAR, 1)] and not warned(out), (rc, r, warned(out)))
        rc, out, t = run(deck(endtim="1."), SW + "swelling_time: 4\n")
        check("B swelling_time 이 해석 종료 시간보다 길면 다 오르지 못한다고 [WARN] · 적은 값대로 쓴다",
              rc == 0 and ramp(t)[1][1] == (4, 1) and len(warned(out)) == 1 and "0.25" in warned(out)[0], (rc, warned(out)))
        rc, out, t = run(deck("*PARAMETER", "R%9s%10s" % ("tend", "100."), endtim="&tend"), SW)
        check("C ENDTIM 이 매개변수고 swelling_time 이 없으면 [WARN] 이 그 칸(&tend)을 말한다",
              rc == 0 and ramp(t) is None and len(warned(out)) == 1 and "&tend" in warned(out)[0] and "swelling_time" in warned(out)[0], (rc, warned(out)))

        for name, m in (("ENDTIM 이 없다", deck()), ("ENDTIM 이 0 이다", deck(endtim="0.0"))):
            rc, out, t = run(m, SW)
            check("C 시간을 모르면(%s) 예전 산출 그대로 · [WARN] 이 swelling_time 을 말한다" % name,
                  rc == 0 and ramp(t) is None and not blocks(t, "*DEFINE_CURVE") and len(blocks(t, "*INITIAL_TEMPERATURE_NODE")) == 1
                  and len(warned(out)) == 1 and "swelling_time" in warned(out)[0], (rc, warned(out)))

        table = ["*DEFINE_TABLE", "%10d" % 9, "%20s" % 0]
        rc, out, t = run(deck(*CURVE, *table, "*INCLUDE", "f.k"), SW + "swelling_time: 1\n", f_k="*KEYWORD\n*DEFINE_FUNCTION\n%10d,f\nf(t)=t\n*END\n" % 11)
        r = ramp(t)
        check("D 곡선 번호는 곡선 · 표 · 함수(인클루드까지) 다음 — 12", rc == 0 and r and r[0] == 12, (rc, r, out[-300:]))
        rc, out, t = run(deck(), "parts:\n  - pid: 5\n    swelling: 0.05\n  - pid: 6\n    swelling: -0.01\nswelling_time: 1\n")
        r = ramp(t)
        check("D 두 파트가 나눠 쓰는 절점도 한 줄씩(열둘) · 곡선 하나", rc == 0 and r and [x[0] for x in r[2]] == list(range(1, 13)) and len(blocks(t, "*DEFINE_CURVE")) == 1, (rc, r))
        rc, out, t = run(deck(long=True), SW + "swelling_time: 0.5\n")
        r = ramp(t, 20) if t else None
        check("D LONG=Y 덱은 20 칸", rc == 0 and r and r[1] == [(0, 0), (0.5, 1), (FAR, 1)] and len(r[2]) == 8, (rc, r, (t or "")[-900:]))

        for name, extra in (("덱에 온도 하중이 있다", ["*LOAD_THERMAL_CONSTANT", "%10d" % 0, "%10s" % "20."]), ("열-구조 연성 덱이다(SOLN 2)", ["*CONTROL_SOLUTION", "%10d" % 2]),
                            ("SOLN 을 02 로 적었다", ["*CONTROL_SOLUTION", "%10s" % "02"]), ("SOLN 이 매개변수라 못 읽는다", ["*CONTROL_SOLUTION", "%10s" % "&sol"])):
            rc, out, t = run(deck(*extra), SW + "swelling_time: 0.5\n")
            check("E %s — 온도 하중을 더하지 않고 [WARN] 이 까닭을 말한다" % name,
                  rc == 0 and ramp(t) is None and len(blocks(t, "*INITIAL_TEMPERATURE_NODE")) == 1 and len(warned(out)) == 1
                  and ("*LOAD_THERMAL_CONSTANT" in warned(out)[0] or "SOLN" in warned(out)[0]), (rc, warned(out)))
        # 이미 있는 온도 하중이 부풀 절점(PID 5 는 1-8)에 걸릴 때만 부딪힌다 — 종류 4 끼리는 함께 쓴다(Vol_I 33-151 · 2026-12-26 — 예전엔 어느 절점에 걸리든 거절해 부풀지 않는 덱이 나갔다)
        NSET = lambda sid, *n: ["*SET_NODE_LIST", "%10d" % sid, "".join("%10d" % x for x in n)]
        VAR = lambda sid, w=10: ["*LOAD_THERMAL_VARIABLE", ("%%%dd" % w) % sid, "".join(("%%%ds" % w) % x for x in ("80.", "20.", 7))]
        far = NSET(3, 9, 10, 11, 12)
        for name, extra, files in (
                ("다른 파트의 절점 세트에", far + VAR(3), {}), ("다른 파트의 절점 하나에(_NODE)", ["*LOAD_THERMAL_VARIABLE_NODE", "%10d%10s%10s%10d" % (12, "80.", "20.", 7), ""], {}),
                ("다른 파트의 범위 세트에(_GENERATE)", ["*SET_NODE_LIST_GENERATE", "%10d" % 3, "%10d%10d" % (9, 999)] + VAR(3), {}),
                ("쉼표로 적은 카드로 다른 파트에", far + ["*LOAD_THERMAL_VARIABLE", "3", "80.,20.,7", ""], {}),
                ("LONG 인클루드의 카드로 다른 파트에", ["*INCLUDE", "t.k"], {"t_k": "\n".join(["*KEYWORD LONG=Y", "*SET_NODE_LIST", "%20d" % 3, "%20d%20d" % (9, 12)] + VAR(3, 20) + ["*END", ""])})):
            rc, out, t = run(deck(*CURVE, *extra), SW + "swelling_time: 0.5\n", **files)
            r = ramp(t.replace("%10d%10s%10s%10d" % (12, "80.", "20.", 7), "").replace("*LOAD_THERMAL_VARIABLE_NODE\n\n", "") if t else None) if t else None
            check("★E 온도 하중이 %s 걸린 덱 — 부풀리는 하중을 쓴다 · 말이 없다" % name, rc == 0 and r and r[1] == [(0, 0), (0.5, 1), (FAR, 1)] and [x[0] for x in r[2]] == list(range(1, 9)) and not warned(out),
                  (rc, r, warned(out)))
        for name, extra, want in (
                ("모든 절점(NSID 0)", VAR(0), "NSID 0"), ("부풀 절점을 담은 세트", NSET(3, 8, 9) + VAR(3), "절점 8"), ("부풀 절점 하나(_NODE)", ["*LOAD_THERMAL_VARIABLE_NODE", "%10d%10s%10s%10d" % (4, "80.", "20.", 7)], "절점 4"),
                ("덱에 없는 세트", VAR(3), "세트 3"), ("요소로 거는 꼴", ["*LOAD_THERMAL_VARIABLE_SHELL", "%10d" % 0], "요소"), ("종류가 다른 꼴", ["*LOAD_THERMAL_CONSTANT_NODE", "%10d%10s" % (12, "20.")], "종류"),
                ("둘째 벌만 겹친다", far + VAR(3) + VAR(0)[1:], "NSID 0")):
            rc, out, t = run(deck(*CURVE, *extra), SW + "swelling_time: 0.5\n")
            check("E 온도 하중이 겹치거나 모르면 — %s — 더하지 않고 [WARN] 이 까닭을 말한다" % name, rc == 0 and "Swelling temperature 0 -> 1" not in (t or "") and len(warned(out)) == 1 and want in warned(out)[0], (rc, warned(out)))
        rc, out, t = run(deck(*(CURVE[:1] + ["%10d" % 2147483647] + CURVE[2:])), SW + "swelling_time: 0.5\n")
        check("E 곡선 번호가 정수 상한이면 온도 하중을 쓰지 않고 [WARN] 이 그 번호를 말한다", rc == 0 and ramp(t) is None and len(warned(out)) == 1 and "2147483647" in warned(out)[0], (rc, warned(out)))
        rc, out, t = run(deck(*(CURVE[:1] + ["%10s" % "&lc"] + CURVE[2:])), SW + "swelling_time: 0.5\n")
        check("E 덱의 곡선 번호가 매개변수면 겹칠 수 있다고 [WARN] · 하중은 쓴다", rc == 0 and ramp(t) and any("&lc" in l for l in warned(out)), (rc, warned(out)))
        for v in ("0", "-1", "abc"):
            rc, out, t = run(deck(), SW + "swelling_time: %s\n" % v)
            check("F swelling_time: %s — rc 1 · 산출 없음 · 칸 이름을 말한다" % v, rc == 1 and t is None and "swelling_time" in out, (rc, out[-300:]))
        rc, out, t = run(deck(endtim="1."), "parts:\n  - pid: 5\n    eps_x: -0.01\nswelling_time: 0.5\n")
        check("F swelling 파트가 없으면 쓰지 않는 칸이라고 [WARN] · 온도 카드 없음", rc == 0 and len(warned(out)) == 1 and "THERMAL" not in t, (rc, warned(out)))

        bare = lambda m: re.sub(r"\*MAT_ELASTIC\n[^*]*", "", m)   # 재질 카드를 뺀 덱
        cards = lambda m: [l for l in (m or "").splitlines() if l[:1] != "$"]
        comma = lambda m: "\n".join(",".join(l.split()) if l[:1] == " " else l for l in m.split("\n"))
        both = "parts:\n  - pid: 5\n    swelling: 0.05\n  - pid: 6\n    %s\nswelling_time: 1\n"
        for name, m in (("고정 칸", deck()), ("LONG=Y", deck(long=True)), ("쉼표", comma(deck()))):
            want, (rc, out, t) = run(m, SW + "swelling_time: 1\n"), run(bare(m), SW + "swelling_time: 1\n")
            check("★G 덱에 *MAT 이 하나도 없어도(%s) 팽창만이면 같은 카드 · rc 0" % name, rc == want[0] == 0 and cards(t) == cards(bare(want[2] or "")) and "*LOAD_THERMAL_VARIABLE_NODE" in t, (rc, want[0], out[-300:]))
        rc, out, t = run(bare(deck("*INCLUDE", "mat.k")), both % "swelling: 0.01", mat_k="*KEYWORD\n*MAT_ELASTIC\n%10d%10s%10s%10s\n*END\n" % (1, "1e-9", 1000.0, 0.3))
        check("★G 재질이 인클루드에 있어도 · 두 파트 다 팽창이어도 rc 0", rc == 0 and len(blocks(t, "*MAT_ADD_THERMAL_EXPANSION")) == 2, (rc, out[-300:]))
        rc, out, t = run(bare(deck()), both % "eps_x: -0.01")
        check("G 누르는 파트가 하나라도 있으면 재질이 있어야 한다 — rc 1 · 산출 없음", rc == 1 and t is None and "No material specified" in out, (rc, out[-300:]))
        rc, out, t = run(deck(), both % "eps_x: -0.01")
        check("G 다른 파트끼리는 팽창과 누르기를 함께 쓴다", rc == 0 and "*INCLUDE" in t and ramp(t), (rc, out[-300:]))
        SAY = "PID 5 에 swelling 과 eps_x · eps_y · eps_z 를 함께 줬다"
        for name, y in (("eps_x", SW + "    eps_x: 0.01\n"), ("eps_y", SW + "    eps_y: 0.01\n"), ("eps_z", SW + "    eps_z: -0.02\n"), ("항목 둘에 나눠", SW + "  - pid: 5\n    eps_z: -0.02\n"),
                        ("항목 둘 · 누르기가 먼저", "parts:\n  - pid: 5\n    eps_z: -0.02\n  - pid: 5\n    swelling: 0.05\n")):
            rc, out, t = run(deck(), y + "swelling_time: 1\n")
            check("★G 한 파트에 swelling 과 %s — rc 1 · 산출 없음 · PID 를 말한다" % name, rc == 1 and t is None and SAY in out and "o.dynain" not in os.listdir(d), (rc, out[-300:]))
        for name, y in (("swelling 과 eps 0", SW + "    eps_x: 0.0\n"), ("eps 와 swelling 0", "parts:\n  - pid: 5\n    swelling: 0.0\n    eps_z: -0.02\n")):
            rc, out, t = run(deck(), y + "swelling_time: 1\n")
            check("G %s — 0 은 적지 않은 것과 같다 · rc 0" % name, rc == 0 and ("*MAT_ADD_THERMAL_EXPANSION" in t) == (y.startswith(SW)) and "함께 줬다" not in out, (rc, out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if FAILS:
        print("\nFAIL %d / %d 항" % (len(FAILS), N[0]))
        for f in FAILS:
            print(" -", f)
        return 1
    print("\nALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
