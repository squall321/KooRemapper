#!/usr/bin/env python3
# replace · strip 이 지운 요소를 가리키는 카드(초기 응력 · 세트 · 이력)를 말없이 남기지 않는지, 앞 단계가 낸 초기 응력을 strip 이 남기지 않는지 보는 회귀
"""지운 요소를 가리키는 카드(2026-12-26).

  A. replace 는 바꾼 파트의 요소를 가리키는 카드가 덱(인클루드까지)에 있으면 rc 1 · 산출 없음 — 절점과 같은 규칙이고, squeeze → replace 를 한 번에 돌린 것과 같은 rc 다.
     예전엔 두 걸음으로 돌리면 *INITIAL_STRESS_SOLID 가 없는 요소를 가리킨 덱을 rc 0 으로 냈다. 칸 뜻을 단정하지 못한 블록만 있으면 막지 않고 [WARN] 한 줄이다.
  B. strip 이 *ELEMENT 를 지우고 그 요소를 가리키는 카드가 남으면 덱은 그대로 쓰고 [WARN] 한 줄이 키워드 · 수를 말한다(단독 · assemble 같은 글). 그 카드도 지우면 말이 없다.
  C. 한 assemble 에서 앞 단계가 낸 초기 응력을 strip 으로 지우라고 하면 rc 1 이다(앞 단계가 더한 *MAT · *SECTION 과 같은 규칙). 예전엔 그 카드가 남았다(두 걸음은 지운다).
사용: python3 -B tools/regress/test_left_element_refs.py <KooRemapper 바이너리>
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


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="leftref_")

    def write(name, text):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def call(cmd, cfg):
        for f in ("o.k", "o.dynain"):
            if os.path.exists(os.path.join(d, f)):
                os.remove(os.path.join(d, f))
        write("o.yaml", cfg)
        r = subprocess.run([b, cmd, "o.yaml"], cwd=d, capture_output=True, text=True, errors="replace", timeout=120)
        log = r.stdout + r.stderr
        made = [f for f in ("o.k", "o.dynain") if os.path.exists(os.path.join(d, f))]
        keys = [l.split()[0] for f in made for l in open(os.path.join(d, f), errors="replace") if l[:1] == "*"]
        return r.returncode, log[log.find("[ERROR]"):] if "[ERROR]" in log else "", [l.strip() for l in log.splitlines() if "[WARN]" in l], keys

    def asm(ops, base, head=""):
        return call("assemble", "base_model: %s\noutput: o\n%soperations:\n%s" % (base, head, ops))

    def strip(keys, base, extra=""):
        return call("strip", "model: %s\noutput: o.k\nkeywords: [%s]\n%s" % (base, ", ".join('"%s"' % k for k in keys), extra))

    def stripop(*keys):
        return "  - type: strip\n    keywords: [%s]\n" % ", ".join('"%s"' % k for k in keys)

    box = T.deck({1: ((0, 0, 0), (4, 4, 2), 1.0), 2: ((9, 0, 0), (2, 2, 1), 1.0)})   # PID 1 — 요소 1 ~ 32 · PID 2 — 33 ~ 36
    write("m.k", box)
    write("flat.k", T.deck({1: ((0, 0, 0), (8, 4, 2), 1.0)}))
    write("bent.k", T.deck({}, plate=1))
    card = lambda e: T.g(e, 1, 0, 0, 0, 0, 0, 0) + "\n" + T.g(*[1.0] * 6, 0.0) + "\n"
    stress = lambda eids: "*INITIAL_STRESS_SOLID\n" + "".join(card(e) for e in eids)
    with_ = lambda text: box.replace("*END", text + "*END")
    rep = T.REMOVE["replace"] % 1
    try:
        print("[A replace]")
        rc, e, w, _ = asm(T.STRESS["squeeze"], "m.k", "dynain_embed: true\n")
        shutil.copy(os.path.join(d, "o.k"), os.path.join(d, "s.k"))
        rc1, e1, _, made1 = asm(rep, "s.k")
        check("★두 걸음 squeeze → replace — rc 1 · 산출 없음 · 카드와 요소 수를 말한다(한 번에 돌린 것과 같은 rc)",
              rc == 0 and rc1 == 1 and not made1 and "replace: 지운 요소(32 개" in e1 and "*INITIAL_STRESS_SOLID" in e1 and "새 번호로 갈음한다" in e1, (rc, rc1, made1, e1[:400]))
        for name, text, kw in (("초기 응력", stress([1, 5]), "*INITIAL_STRESS_SOLID"), ("요소 세트", "*SET_SOLID\n" + T.g(7) + "\n" + T.g(1, 2, 33) + "\n", "*SET_SOLID"),
                               ("요소 이력", "*DATABASE_HISTORY_SOLID\n" + T.g(3, 34) + "\n", "*DATABASE_HISTORY_SOLID")):
            write("a.k", with_(text))
            rc, e, w, made = asm(rep, "a.k")
            check("★%s(%s)가 바꾼 파트의 요소를 가리키면 rc 1 · 산출 없음" % (name, kw), rc == 1 and not made and kw in e, (rc, made, e[:300], w))
        write("i.dynain", "*KEYWORD\n" + stress([1, 5]) + "*END\n")
        write("a.k", with_("*INCLUDE\ni.dynain\n"))
        rc, e, w, made = asm(rep, "a.k")
        check("★인클루드 안의 초기 응력도 rc 1 · 파일 이름", rc == 1 and not made and "i.dynain" in e, (rc, made, e[:300]))
        write("a.k", with_(stress([33, 34]) + "*SET_SOLID\n" + T.g(7) + "\n" + T.g(33) + "\n*SET_SHELL\n" + T.g(8, 0, 0, 0, 0) + "\n" + T.g(1) + "\n"))
        rc, e, w, made = asm(rep, "a.k")
        check("다른 파트의 요소 · 다른 족의 같은 번호를 가리키면 예전 그대로 바꾼다", rc == 0 and made and not [x for x in w if "지운 요소" in x], (rc, made, w, e[:300]))
        write("a.k", with_("*SET_SOLID_GENERATE\n" + T.g(7) + "\n" + T.g(33, 36) + "\n"))
        rc, e, w, made = asm(rep, "a.k")
        said = [x for x in w if "*SET_SOLID_GENERATE" in x and "단정하지 못한" in x]
        check("★칸 뜻을 단정하지 못한 블록은 막지 않고 한 줄로 말한다", rc == 0 and made and len(said) == 1, (rc, made, w, e[:300]))

        print("[B strip]")
        says = lambda w: [x for x in w if "지운 요소" in x]
        write("a.k", with_(stress(range(1, 33)) + "*SET_SOLID\n" + T.g(7) + "\n" + T.g(1, 2, 33) + "\n"))
        out = {}
        for op, go in (("strip", lambda *k: strip(k, "a.k")), ("assemble", lambda *k: asm(stripop(*k), "a.k"))):
            rc, e, w, made = go("*ELEMENT_SOLID")
            s = out[op] = says(w)
            check("★%s — *ELEMENT_SOLID 를 지우고 남은 카드를 [WARN] 한 줄로 말한다(덱은 그대로 쓴다)" % op, rc == 0 and "*INITIAL_STRESS_SOLID" in made and "*ELEMENT_SOLID" not in made and len(s) == 1 and
                  "지운 요소 36 개" in s[0] and "*INITIAL_STRESS_SOLID 32 곳(첫 요소 1)" in s[0] and "*SET_SOLID 3 곳(첫 요소 1)" in s[0], (rc, w, e[:300]))
            rc, e, w, made = go("*ELEMENT_SOLID", "*INITIAL_STRESS_SOLID", "*SET_SOLID")
            check("%s — 그 카드도 함께 지우면 말이 없다" % op, rc == 0 and "*INITIAL_STRESS_SOLID" not in made and not says(w), (rc, w, e[:300]))
            rc, e, w, made = go("*INITIAL_STRESS_SOLID")
            check("%s — 요소를 지우지 않으면 말이 없다" % op, rc == 0 and "*ELEMENT_SOLID" in made and not says(w), (rc, w))
        check("★단독과 assemble 의 글이 같다", out["strip"] and out["strip"] == out["assemble"], out)
        rc, e, w, made = asm(stripop("*ELEMENT_SOLID") + stripop("*INITIAL_STRESS_SOLID", "*SET_SOLID"), "a.k")
        check("한 assemble 의 뒤 strip 이 그 카드를 지우면 말이 없다(다 돌고 본다)", rc == 0 and "*INITIAL_STRESS_SOLID" not in made and not says(w), (rc, w, e[:300]))
        write("b.k", with_("*ELEMENT_SHELL\n" + "".join("%8d" % v for v in (1, 1, 1, 2, 7, 6)) + "\n" + stress([1])))
        for op, go in (("strip", lambda *k: strip(k, "b.k")), ("assemble", lambda *k: asm(stripop(*k), "b.k"))):
            rc, e, w, made = go("*ELEMENT_SHELL")
            check("%s — 셸을 지웠는데 같은 번호의 솔리드 카드면 말이 없다" % op, rc == 0 and "*ELEMENT_SHELL" not in made and "*INITIAL_STRESS_SOLID" in made and not says(w), (rc, w, e[:300]))
        for name, head, wide in (("LONG=Y", "*KEYWORD LONG=Y", 20), ("쉼표", "*KEYWORD", 0)):
            put = (lambda *v: "".join("%20s" % x for x in v)) if wide else (lambda *v: ",".join(str(x) for x in v))
            L = [head, "*NODE"] + [put(i + 1, float(i % 2), float(i // 2 % 2), float(i // 4)) for i in range(8)] + ["*ELEMENT_SOLID", put(9, 1), put(1, 2, 4, 3, 5, 6, 8, 7)]
            L += ["*INITIAL_STRESS_SOLID", put(9, 1, 0, 0, 0, 0, 0, 0), put(*[1.0] * 6, 0.0), "*END"]
            write("c.k", "\n".join(L) + "\n")
            got = [says(strip(["*ELEMENT_SOLID"], "c.k")[2]), says(asm(stripop("*ELEMENT_SOLID"), "c.k")[2])]
            check("★%s 덱도 같다" % name, all(len(s) == 1 and "지운 요소 1 개" in s[0] and "(첫 요소 9)" in s[0] for s in got), got)

        print("[C 앞 단계가 낸 초기 응력]")
        shell = T.STRESS["formstrain"].replace("target_pid: 3", "target_pid: 1")
        write("p.k", T.deck({}, plate=1))
        for emb in ("true", "false"):
            for name, ops, base, kw in (("squeeze", T.STRESS["squeeze"], "m.k", "*INITIAL_STRESS_SOLID"), ("formstrain", shell, "p.k", "*INITIAL_STRESS_SHELL")):
                rc, e, w, made = asm(ops + stripop(kw), base, "dynain_embed: %s\n" % emb)
                check("★%s 뒤의 strip %s(dynain_embed %s) — rc 1 · 산출 없음 · 나눠 돌리라고 말한다" % (name, kw, emb), rc == 1 and not made and "strip:" in e and kw in e and "앞 op 이 덧붙인" in e, (rc, made, e[:300]))
        old = with_(stress([33]))
        write("a.k", old)
        rc, e, w, made = asm(stripop("*INITIAL_STRESS_SOLID") + T.STRESS["squeeze"], "a.k", "dynain_embed: true\n")
        check("strip 을 앞에 두면 덱의 옛 카드만 지우고 새 응력은 남는다", rc == 0 and made.count("*INITIAL_STRESS_SOLID") == 1 and not [x for x in w if "두 벌" in x], (rc, made, w, e[:300]))
        rc, e, w, made = asm(T.STRESS["squeeze"] + stripop("*INITIAL_STRESS_SHELL"), "m.k", "dynain_embed: true\n")
        check("다른 족의 응력을 지우라는 것은 막지 않는다", rc == 0 and "*INITIAL_STRESS_SOLID" in made, (rc, e[:300]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%d 항 가운데 실패 %d" % (N[0], len(FAILS)))
    for f in FAILS:
        print("FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
