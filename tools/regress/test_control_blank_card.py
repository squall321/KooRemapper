#!/usr/bin/env python3
# *CONTROL 카드를 고치는 op 여섯이 빈 카드 · 카드 없는 키워드 · 칸 꼴마다 제 카드에 쓰는지 재는 회귀 시험
"""빈 *CONTROL 카드 (2026-12-22 · 적대적 검토 B6).

무엇이 문제였나.

  빈 줄은 카드다(칸이 모두 기본값). 카드를 고치는 자리들이 빈 줄을 건너뛰었다.
    assemble `control` — 열 줄 안의 다음 데이터 줄을 찾느라 **다음 키워드의 카드**에 썼다(*CONTROL_TERMINATION 이 비면 뒤 *SECTION 의 SECID 칸에
      0.25). 늘 10 칸으로 써 LONG · `+` · 콤마 카드도 깨졌고, `+` 나 꼬리글이 붙은 키워드는 못 찾아 둘째 카드를 덧붙였다. 같은 실행에서 control 을
      두 번 쓰면 둘째가 첫째의 카드를 못 보고 하나 더 냈다(뒤 카드의 TSSFAC 0.90 이 앞에서 준 값을 덮는다).
    implicit · modal · relax · optimize · stabilize — 빈 카드에 쓰지 못하고 「(OK)」 라 말하거나 말이 없었다. *CONTROL_ACCURACY · *CONTROL_SOLID 는 카드를
      하나 더 냈다.
    optimize 의 DT2MS · Q1 · Q2 읽기는 10 칸으로 잘라 LONG · `+` · 콤마 카드의 경고를 빠뜨렸다.
  모두 rc 0 이었다.

무엇을 보나. 칸 꼴 넷(표준 · LONG · `+` · 콤마) × 카드 꼴 다섯(값이 든 카드 · 빈 줄 · 카드 없음 · 주석만 · 키워드 꼬리글)
  A. assemble control — 다섯 카드의 값 · 다른 카드는 그대로 · 키워드마다 블록 하나
  B. 단독 op 다섯 — 고친 값 · 다른 카드는 그대로 · 키워드마다 블록 하나
  C. 한 실행의 control 두 번 — 카드 하나에 값이 다 든다
  D. optimize 의 DT2MS · BULK 경고가 칸 꼴마다 같다
  E. dynamic_relaxation: true — 접미사 · 꼬리글이 붙은 *CONTROL_TERMINATION 을 알아본다(둘째 카드를 내지 않는다) · 이완 카드는 켠 것(IDRFLG 1)이다.
     덱에 이완을 끈 카드(IDRFLG 0 · 빈 칸 · -999)가 있으면 그 칸만 1 로 바꾸고 [WARN] 한 줄, 켠 카드(1 · 5) · &이름은 그대로다(2026-12-23)
  F. 고칠 카드가 없는 control — 읽는 키가 없거나 값이 모두 0 · 꺼짐이면 까닭과 읽는 키를 [WARN] 한 줄로 말한다 · 카드는 그대로(2026-12-26 — 전엔 0 장이라는 말뿐)

usage: test_control_blank_card.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_control_card_width as C  # noqa: E402 — 같은 덱 · 같은 카드 읽개

FAILS = []
BIN = ""
FORMS = ("std", "long", "plus", "comma")
STATES = ("full", "blank", "none", "comment", "tail")
NAME = {"full": "값이 든 카드", "blank": "빈 줄", "none": "카드 없음", "comment": "주석만", "tail": "꼬리글"}


def check(name, cond, detail=""):
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-700:]))
    return cond


def deck(form, state):
    out, ctl = [], False
    for l in C.deck(form).split("\n"):
        if l.startswith("*"):
            ctl = l.startswith("*CONTROL")
            tail = "   " if form == "plus" else "   운전 카드"   # 폭 접미사는 줄 맨 끝에만 온다(정본 stripKeyword) — `+` 뒤에는 빈칸만
            out.append(l + (tail if ctl and state == "tail" else ""))
            if ctl and state in ("blank", "comment"):
                out.append("" if state == "blank" else "$ 카드가 없다")
        elif not ctl or state in ("full", "tail"):
            out.append(l)
    return "\n".join(out)


def run(d, args, files):
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    for n, t in files.items():
        with open(os.path.join(d, n), "w", encoding="utf-8") as f:
            f.write(t)
    p = subprocess.run([BIN] + args, cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    o = os.path.join(d, "o.k")
    ok = os.path.exists(o)
    return p.returncode, (C.cards(o) if ok else {}), (open(o, encoding="utf-8").read() if ok else ""), p.stdout + p.stderr


def dup(text):
    """두 번 넘게 나오는 *CONTROL 키워드"""
    k = [re.split(r"[+\s]", l)[0] for l in text.split("\n") if l.startswith("*CONTROL")]
    return sorted({x for x in k if k.count(x) > 1})


def judge(name, d, form, state, args, yaml, want, gone=()):
    src = deck(form, state)
    rc, got, text, log = run(d, args, {"m.k": src, "a.yaml": yaml})
    with open(os.path.join(d, "in.k"), "w", encoding="utf-8") as f:
        f.write(src)
    before = C.cards(os.path.join(d, "in.k"))
    bad = {k: (got.get(k), v) for k, v in want.items() if got.get(k) != v}
    other = {k: (got.get(k), v) for k, v in before.items() if k not in want and k not in gone and got.get(k) != v}
    check("%s · %s · %s" % (name, form, NAME[state]), rc == 0 and not bad and not other and not dup(text), (rc, "값", bad, "다른 카드", other, "겹침", dup(text), log[-250:]))
    return log


CTL = ("base_model: m.k\noutput: o\noperations:\n  - type: control\n    endtime: 0.25\n    tssfac: 0.6\n    dt2ms: -2.0e-7\n    hgen: 2\n    rwen: 2\n"
       "    ihq: 5\n    qh: 0.05\n    q1: 1.4\n    q2: 0.07\n")


def sec_a(d):
    print("[A assemble control]")
    for form in FORMS:
        for state in STATES:
            full = state in ("full", "tail")
            judge("A control", d, form, state, ["assemble", "a.yaml"], CTL,
                  {"*CONTROL_TERMINATION": [[0.25]], "*CONTROL_TIMESTEP": [[0, 0.6, 0, 0, -2e-7]], "*CONTROL_ENERGY": [[2, 2, 1, 1] if full else [2, 2]],
                   "*CONTROL_HOURGLASS": [[5, 0.05]], "*CONTROL_BULK_VISCOSITY": [[1.4, 0.07]]})


def sec_b(d):
    print("[B 단독 op]")
    man = ("model: m.k\noutput: o.k\nstabilize: explicit\nlevel: 0\nhgen: 2\nrwen: 2\nslnten: 2\nrylen: 2\nosu: 1\ninn: 4\nihq: 6\nqh: 0.05\nshlthk: 2\nislchk: 2\n"
           "nsbcs: 5\nxpene: 3.0\ntssfac: 0.5\nbwc: 1\nmiter: 2\nbulk_q1: 2.0\nbulk_q2: 0.1\n")
    imp = ("*CONTROL_BULK_VISCOSITY",)
    for form in FORMS:
        for state in STATES:
            f = state in ("full", "tail")
            judge("B implicit", d, form, state, ["implicit", "a.yaml"], "model: m.k\noutput: o.k\nlevel: 5\nendtime: 0.25\n",
                  {"*CONTROL_TERMINATION": [[0.25]], "*CONTROL_TIMESTEP": [[0, 0.9]]}, imp)
            judge("B modal", d, form, state, ["modal", "a.yaml"], "model: m.k\noutput: o.k\nnmode: 5\n", {"*CONTROL_TIMESTEP": [[0, 0.9]]}, imp)
            judge("B relax", d, form, state, ["relax", "a.yaml"], "model: m.k\noutput: o.k\nlevel: 3\nendtime: 0.25\n", {"*CONTROL_TERMINATION": [[0.25]]})
            log = judge("B optimize", d, form, state, ["optimize", "a.yaml"], "model: m.k\noutput: o.k\noptimize: rubber\npids: [1]\ntssfac: 0.6\n",
                        {"*CONTROL_TIMESTEP": [[0, 0.6, 0, 0, -1e-7] if f else [0, 0.6]], "*CONTROL_ENERGY": [[2, 2, 2, 2]], "*CONTROL_ACCURACY": [[0, 4]]})
            check("B optimize · %s · %s — 고친 카드를 (OK) 라 하지 않는다" % (form, NAME[state]), not re.search(r"(ACCURACY|ENERGY|TIMESTEP).*OK\)", log), log[-500:])
            log = judge("B stabilize", d, form, state, ["stabilize", "a.yaml"], man,
                        {"*CONTROL_ENERGY": [[2, 2, 2, 2]], "*CONTROL_ACCURACY": [[1, 4]], "*CONTROL_SHELL": [[20, 0, -1, 0, 2, 1, 2] if f else [0, 0, 0, 0, 0, 1, 2]],
                         "*CONTROL_TIMESTEP": [[0, 0.5, 0, 0, -1e-7] if f else [0, 0.5]], "*CONTROL_HOURGLASS": [[6, 0.05]],
                         "*CONTROL_CONTACT": [[0.1, 0, 2, 2, 0, 0, 1] if f else [0, 0, 2, 2], [0, 0, 5, 0, 3]], "*CONTROL_BULK_VISCOSITY": [[2, 0.1]]})
            check("B stabilize · %s · %s — 고친 카드를 OK 라 하지 않는다" % (form, NAME[state]), ": OK" not in log and "(OK)" not in log, log[-500:])


def sec_c(d):
    print("[C 한 실행의 control 두 번]")
    y = "base_model: m.k\noutput: o\noperations:\n  - type: control\n    tssfac: 0.6\n    endtime: 0.1\n  - type: control\n    dt2ms: -2.0e-7\n    endtime: 0.25\n"
    for form in ("std", "long"):
        src = "\n".join(l for b in re.split(r"(?m)^(?=\*)", deck(form, "full")) if not b.startswith("*CONTROL") for l in [b.rstrip("\n")])
        rc, got, text, log = run(d, ["assemble", "a.yaml"], {"m.k": src + "\n", "a.yaml": y})
        check("C %s — 카드 하나에 TSSFAC 0.6 · DT2MS -2e-7 · ENDTIM 0.25" % form, rc == 0 and not dup(text) and got.get("*CONTROL_TIMESTEP") == [[0, 0.6, 0, 0, -2e-7]] and
              got.get("*CONTROL_TERMINATION") == [[0.25]], (rc, got, dup(text), log[-300:]))


def sec_d(d):
    print("[D optimize 의 읽기]")
    ref = None
    for form in FORMS:
        rc, _, _, log = run(d, ["optimize", "a.yaml"], {"m.k": deck(form, "full"), "a.yaml": "model: m.k\noutput: o.k\noptimize: rubber\npids: [1]\n"})
        msg = [l.strip() for l in log.split("\n") if "DT2MS" in l or "BULK" in l or "TSSFAC" in l]
        ref = ref or msg
        check("D %s — DT2MS -1.0E-7 · Q1 1.20 Q2 0.030 경고" % form, rc == 0 and msg == ref and any("DT2MS=-1.0E-7" in m for m in msg) and any("Q1=1.20 Q2=0.030" in m for m in msg), msg)


def sec_e(d):
    print("[E dynamic_relaxation]")
    bent = open(os.path.join(HERE, "..", "..", "examples", "formstrain", "bent_shell.k"), encoding="utf-8").read()
    y = "base_model: m.k\noutput: o\ndynain_embed: true\ndynamic_relaxation: true\noperations:\n  - type: formstrain\n    target_pid: 1\n"
    for tag, kw, w in (("표준", "*CONTROL_TERMINATION", 10), ("꼬리 공백", "*CONTROL_TERMINATION  ", 10), ("꼬리글", "*CONTROL_TERMINATION 끝", 10), ("+", "*CONTROL_TERMINATION+", 20)):
        rc, got, text, log = run(d, ["assemble", "a.yaml"], {"m.k": bent.replace("*NODE", kw + "\n" + "0.5".rjust(w) + "\n*NODE", 1), "a.yaml": y})
        n = len([l for l in text.split("\n") if l.startswith("*CONTROL_TERMINATION")])
        check("E %s — *CONTROL_TERMINATION 하나 · ENDTIM 0(DR 만)" % tag, rc == 0 and n == 1 and "*CONTROL_DYNAMIC_RELAXATION" in text and
              (got.get("*CONTROL_TERMINATION") or [[0.5]])[0][:1] in ([0], [0.0], []), (rc, n, got.get("*CONTROL_TERMINATION"), log[-300:]))
        at = text[text.find("\n*CONTROL_DYNAMIC_RELAXATION"):].split("\n")
        flag = next((l for l in at[2:4] if l and l[0] not in "$*"), "")[70:80].strip()
        check("E %s — 이완 카드의 IDRFLG 1(켠 이완 — 0 은 Not active)" % tag, flag == "1", at[:5])
    for form, sfx, w in (("표준", "", 10), ("+", "+", 20), ("콤마", "", 0)):
        row = lambda flag: ",".join(["300", "2.0E-4", "", "", "", "", "", flag]) if w == 0 else "300".rjust(w) + "2.0E-4".rjust(w) + " " * 5 * w + flag.rjust(w)
        for flag, want in (("0", "1"), ("", "1"), ("-999", "1"), ("1", "1"), ("5", "5"), ("&idr", "&idr")):
            src = bent.replace("*NODE", "*CONTROL_DYNAMIC_RELAXATION" + sfx + "\n" + row(flag) + "\n*NODE", 1)
            rc, got, text, log = run(d, ["assemble", "a.yaml"], {"m.k": src, "a.yaml": y})
            L = text.split("\n")
            at = [i for i, l in enumerate(L) if l.startswith("*CONTROL_DYNAMIC_RELAXATION")]
            c = L[at[0] + 1] if at else ""
            cell = [x.strip() for x in (c.split(",") if "," in c else [c[k:k + (w or 10)] for k in range(0, 8 * (w or 10), w or 10)])]
            warn = [l for l in log.split("\n") if "[WARN]" in l and "이완을 끄고 있어" in l]
            say = "IDRFLG %s)" % (flag or "빈 칸")
            check("E 덱의 이완 카드 %s · IDRFLG 「%s」 → %s · 다른 칸 그대로 · 경고 %d 줄" % (form, flag, want, flag != want), rc == 0 and len(at) == 1 and cell[7:8] == [want] and
                  cell[:2] == ["300", "2.0E-4"] and len(warn) == (flag != want) and all(say in x for x in warn), (rc, at, c, warn, log[-200:]))


def sec_f(d):
    print("[F 고칠 카드가 없는 control]")
    for form in ("std", "long"):
        src = deck(form, "full")
        rc, plain, _, _ = run(d, ["assemble", "a.yaml"], {"m.k": src, "a.yaml": "base_model: m.k\noutput: o\noperations:\n  - type: identity\n"})
        for y, want in (("", 1), ("endtim: 0.5", 1), ("endtime: 0", 1), ("energy: false", 1), ("qh: 0.1", 1), ("bulk_type: 1", 1), ("tssfac: 0", 1), ("endtime: 0.5", 0), ("energy: true", 0), ("dt2ms: 0", 0)):
            rc, got, _, log = run(d, ["assemble", "a.yaml"], {"m.k": src, "a.yaml": "base_model: m.k\noutput: o\noperations:\n  - type: control\n" + ("    " + y + "\n" if y else "")})
            w = [l.strip() for l in log.splitlines() if "[WARN] [control]" in l]
            check("F %s%s · %s — %s" % ("★" if want else "", form, y or "키 없음", "읽는 키를 말한다 · 카드는 그대로" if want else "말이 없다"),
                  rc == 0 and len(w) == want and (not want or got == plain and all(k in w[0] for k in ("endtime", "tssfac", "dt2ms", "ihq", "q1", "energy"))), (rc, w, got == plain, log[-300:]))


def main():
    global BIN
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    BIN = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="ctlblank_")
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
