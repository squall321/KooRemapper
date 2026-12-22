#!/usr/bin/env python3
# target_pid · target_pids 값 회귀 시험 — 따옴표 칸 · 못 읽는 값 · 두 키 함께 · 빈 값이 단독 · assemble 에서 같은 파트에 닿는가
"""target_pid · target_pids 값(2026-12-04 · 리뷰 6 · 8 · 9) · dynain_embed 의 참 · 거짓.

왜 이 시험이 있나.

  ① 따옴표 칸 — PyYAML 은 수 같은 글자를 따옴표로 쓴다(target_pids: ['2']). 값 함수(AssemblyConfigReader::parsePidValue)가 칸을
     쉼표로만 갈라 "'2'" 를 stoi 하다 던졌고, 부르는 쪽 catch(...) 가 먹어 목록이 빈 채 0 — **모든 파트**를 고쳤다(rc 0).
  ② 못 읽는 값 — 'target_pids: 2, 3'(PyYAML 은 글자 '2, 3') · 'x' · '[]' 도 같은 길로 모든 파트였다. 이제 rc 1.
  ③ target_pid 와 target_pids 를 함께 주면 뒤 키가 앞 키를 말없이 지웠다. 설명서는 「target_pid 하나 | target_pids 목록」 — 이제 rc 1.
  ④ 빈 'target_pids:'(블록 항목도 없음) — 설명서는 「값이 비었다」 경고 한 줄이라 적었는데 단독 bend 는 rc 1 이었다. 설명서대로 경고하고
     키를 안 준 것으로 본다(모든 파트 — 생략과 같다).
  ⑤ dynain_embed: True · TRUE · on — 공통 참 · 거짓 규칙(yamlBoolValue — PyYAML 이 참으로 읽는 꼴)으로 읽는다. 예전엔 소문자
     true · yes · 1 만 참이라 거짓으로 읽어 초기 카드를 .dynain 으로 따로 썼다.
  ⑥ dynain_embed 를 참 · 거짓으로 못 읽으면(maybe · 2) assemble · 단독 op 모두 rc 1 · 아무것도 쓰지 않는다(사용자 결정 2026-12-04
     「둘 다 rc 1」). 예전엔 단독 op 이 경고 한 줄 뒤 거짓으로 읽어 rc 0 — 초기 카드를 .dynain 으로 따로 썼다. 그 키를 읽는 단독 op
     열다섯 모두(도움말 사례 그대로 + 맨 위 dynain_embed: maybe)를 돌린다 — 한 op 의 판정을 되돌리면 그 줄이 빨개진다.
  ⑦ assemble 의 cnrb2solid 가 target_pid · target_pids 를 말없이 버리고 **모든 CNRB** 를 볼트로 바꿨다(rc 0 · 2026-12-22 고침 — PID 배정 함수에
     갈래가 없었다). 이제 고른 CNRB 만 바꾸고, 덱에 없는 PID 는 cnrb2spring 처럼 rc 1 · 출력 없음.

무엇을 보나 — elform(단독 · assemble)을 examples/merge/three_layer.k(파트 1 · 2 · 3)에, bend · formstrain 을 generate box 에 돌린다.

usage: test_target_pid_values.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

KR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KR, "tools", "help"))
from ops_help import OPS  # noqa: E402

FAILS = []
SPECS = {o["name"]: o for o in OPS}
DECK = os.path.join(KR, "examples", "merge", "three_layer.k")


def check(name, cond, detail=""):
    print("  %-76s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s%s" % (name, ("   " + str(detail).strip()[:400]) if detail else ""))


def run(binary, cwd, args):
    p = subprocess.run([binary] + args, cwd=cwd, capture_output=True, text=True, timeout=600,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def elforms(p):
    if not os.path.exists(p):
        return None
    t = open(p, encoding="utf-8", errors="replace").read().split("\n")
    secs, parts = {}, {}
    for i, l in enumerate(t):
        if l.startswith("*SECTION_SOLID"):
            j = i + 1
            while t[j].startswith("$"):
                j += 1
            secs[int(t[j][0:10])] = int(t[j][10:20])
    for i, l in enumerate(t):
        if l.startswith("*PART"):
            j = i + 2
            while t[j].startswith("$"):
                j += 1
            parts[int(t[j][0:10])] = secs.get(int(t[j][10:20]))
    return parts


def last_error(out):
    e = [l for l in out.splitlines() if "ERROR" in l]
    return e[-1] if e else ""


def elform_case(binary, root, label, form, want):
    """want — {pid: elform} 이면 rc 0 과 그 값, 'rc1' 이면 rc 1 · 산출 없음."""
    for mode in ("elform", "assemble"):
        d = os.path.join(root, "e%d" % len(os.listdir(root)))
        os.makedirs(d)
        shutil.copy(DECK, os.path.join(d, "three_layer.k"))
        with open(os.path.join(d, "c.yaml"), "w", newline="\n") as f:
            f.write("base_model: three_layer.k\noutput: out\noperations:\n  - type: elform\n    target_elform: 2\n    %s\n" % form)
        rc, out = run(binary, d, [mode, "c.yaml"])
        got = elforms(os.path.join(d, "out.k"))
        if want == "rc1":
            check("%-8s %s — rc 1 · 산출 없음 · 까닭을 댄다" % (mode, label),
                  rc == 1 and got is None and last_error(out) != "", (rc, got, last_error(out)))
        else:
            check("%-8s %s — %s" % (mode, label, want), rc == 0 and got == want, (rc, got, last_error(out)))


# dynain_embed 를 읽는 op — assemble 과 그 키를 공통 키로 읽는 단독 op 열다섯(standalone_ops.cpp 의 parseCommonKey)
DYNAIN_OPS = ["assemble", "wrap", "update", "restack", "bend", "indent", "formstrain", "convert", "refine", "elform", "disconnect", "iga",
              "warpage", "offset", "id_floor", "cad_solid_merge_to_deck"]


def three_bolts():
    """bolt_simple.k 의 볼트를 x +100 · +200 에 두 벌 더 — CNRB 200 · 201 · 202 (NSID 1 · 2 · 3 · PNODE 1 · 101 · 201)"""
    src = open(os.path.join(KR, "examples", "cnrb2solid", "bolt_simple.k")).read()
    nodes, on = [], False
    for l in src.splitlines():
        if l.startswith("*"):
            on = l.strip() == "*NODE"
        elif on and l.strip() and l[0] != "$":
            t = l.split()
            nodes.append((int(t[0]), [float(v) for v in t[1:4]]))
    add = ["*NODE"]
    for k in (1, 2):
        add += ["%8d%16.6f%16.6f%16.6f" % (n + 100 * k, x[0] + 100.0 * k, x[1], x[2]) for n, x in nodes]
    for k in (1, 2):
        ids = [n + 100 * k for n, _x in nodes if n != 1]
        add += ["*SET_NODE_LIST", "%10d" % (k + 1)] + ["".join("%10d" % n for n in ids[i:i + 8]) for i in range(0, len(ids), 8)]
        add += ["*CONSTRAINED_NODAL_RIGID_BODY", "%10d%10d%10d%10d" % (200 + k, 0, k + 1, 1 + 100 * k)]
    return src.replace("*END", "\n".join(add) + "\n*END", 1)


def cnrb_case(binary, root, tag, pid_lines, deck, files=None, head=""):
    """assemble 의 cnrb2solid — (rc, 글, 남은 CNRB PID, 지은 볼트 PID, 남은 *NODE 번호 가운데 PNODE)"""
    d = os.path.join(root, "cnrb_" + tag)
    os.makedirs(d)
    open(os.path.join(d, "b.k"), "w").write(deck)
    for n, t in (files or {}).items():
        open(os.path.join(d, n), "w").write(t)
    open(os.path.join(d, "a.yaml"), "w").write("base_model: b.k\noutput: o\n" + head + "operations:\n  - type: cnrb2solid\n" + pid_lines +
                                               "    E: 200000.0\n    PR: 0.3\n    RHO: 7.85e-9\n    num_circum_nodes: 8\n")
    rc, out = run(binary, d, ["assemble", "a.yaml"])
    o = os.path.join(d, "o.k")
    if not os.path.exists(o):
        return rc, out, None, None, None
    L = [l for l in open(o, encoding="utf-8", errors="replace").read().splitlines() if not l.startswith("$")]
    left, made, pn, on = [], set(), set(), ""
    for i, l in enumerate(L):
        if l.startswith("*"):
            on = l.strip()
            if on.startswith("*CONSTRAINED_NODAL_RIGID_BODY"):
                left.append(int(L[i + (2 if "TITLE" in on else 1)][:10]))
        elif on == "*NODE" and int(l.split()[0]) in (1, 101, 201):
            pn.add(int(l.split()[0]))
        elif on == "*ELEMENT_SOLID":
            made.add(int(l[8:16]))
    return rc, out, sorted(left), sorted(made), sorted(pn)


def bad_dynain_case(binary, root, op, val):
    """도움말 사례(ops_help)를 차린 뒤 마지막 명령의 YAML 맨 위에 dynain_embed: <val> 을 넣어 돌린다 — (rc, 출력, 새로 생긴 파일)."""
    spec = SPECS[op]
    d = os.path.join(root, "bad_%s_%s" % (op, val))
    os.makedirs(d)
    for need in spec["needs"]:
        os.makedirs(os.path.dirname(os.path.join(d, need)), exist_ok=True)
        shutil.copy(os.path.join(KR, need), os.path.join(d, need))
    for fname, content in spec["files"].items():
        with open(os.path.join(d, fname), "w", newline="\n") as f:
            f.write(content)
    for c in spec["cmds"][:-1]:
        assert run(binary, d, c.split()[1:])[0] == 0, c
    args = spec["cmds"][-1].split()[1:]
    yf = [a for a in args if a.endswith(".yaml")][-1]
    text = open(os.path.join(d, yf)).read()
    lines = [l for l in text.split("\n") if not l.startswith("dynain_embed:")]
    lines.insert(0, "dynain_embed: %s" % val)
    with open(os.path.join(d, yf), "w", newline="\n") as f:
        f.write("\n".join(lines))
    before = set()
    for top, _, files in os.walk(d):
        before.update(os.path.join(top, f) for f in files)
    rc, out = run(binary, d, args)
    after = set()
    for top, _, files in os.walk(d):
        after.update(os.path.join(top, f) for f in files)
    return rc, out, sorted(os.path.relpath(f, d) for f in after - before)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="tpid_")
    try:
        print("[① 따옴표 칸 · 범위]")
        two = {1: 1, 2: 2, 3: 1}
        elform_case(binary, root, "target_pids: ['2']", "target_pids: ['2']", two)
        elform_case(binary, root, "target_pids: [3, '2']", "target_pids: [3, '2']", {1: 1, 2: 2, 3: 2})
        elform_case(binary, root, "target_pids: ['2-3']", "target_pids: ['2-3']", {1: 1, 2: 2, 3: 2})
        elform_case(binary, root, "target_pid: '2'", "target_pid: '2'", two)
        elform_case(binary, root, "블록 목록 - '2'", "target_pids:\n      - '2'", two)
        print("[② 못 읽는 값은 rc 1 — 모든 파트로 떨어지지 않는다]")
        elform_case(binary, root, "target_pids: 2, 3(평문 — 글자 '2, 3')", "target_pids: 2, 3", "rc1")
        elform_case(binary, root, "target_pids: [2, x]", "target_pids: [2, x]", "rc1")
        elform_case(binary, root, "target_pids: []", "target_pids: []", "rc1")
        elform_case(binary, root, "target_pid: 2abc", "target_pid: 2abc", "rc1")
        elform_case(binary, root, "블록 목록 - x", "target_pids:\n      - x", "rc1")
        print("[③ target_pid 와 target_pids 를 함께 — rc 1]")
        elform_case(binary, root, "target_pid: 1 + target_pids: [2]", "target_pid: 1\n    target_pids: [2]", "rc1")
        elform_case(binary, root, "target_pids: [2] + target_pid: 3", "target_pids: [2]\n    target_pid: 3", "rc1")

        print("[④ 빈 target_pids: — 경고 한 줄 · 키를 안 준 것(모든 파트)]")
        box = SPECS["bend"]["files"]["box.yaml"]
        d = os.path.join(root, "bend_empty")
        os.makedirs(d)
        with open(os.path.join(d, "box.yaml"), "w", newline="\n") as f:
            f.write(box)
        assert run(binary, d, ["generate", "box", "box.yaml"])[0] == 0
        with open(os.path.join(d, "b.yaml"), "w", newline="\n") as f:
            f.write("base_model: box.k\noutput: bent\noperations:\n  - type: bend\n    target_pids:\n    plane: xy\n"
                    "    mode: deform\n    source: formula\n    expression: \"0.5 * sin(pi*x1/L1)\"\n")
        rc, out = run(binary, d, ["bend", "b.yaml"])
        warn = [l for l in out.splitlines() if "값이 비었다" in l]
        check("bend 'target_pids:'(빈 값) — rc 0 · 「target_pids 값이 비었다」 경고 · 산출",
              rc == 0 and len(warn) == 1 and os.path.exists(os.path.join(d, "bent.k")), (rc, warn, last_error(out)))

        print("[⑤ dynain_embed: True · TRUE · on — 덱 안에 초기 카드]")
        for val in ("True", "TRUE", "on", "yes"):
            for mode in ("formstrain", "assemble"):
                spec = SPECS["formstrain"]
                d = os.path.join(root, "dyn_%s_%s" % (mode, val))
                os.makedirs(d)
                for need in spec["needs"]:
                    os.makedirs(os.path.dirname(os.path.join(d, need)), exist_ok=True)
                    shutil.copy(os.path.join(KR, need), os.path.join(d, need))
                for fname, content in spec["files"].items():
                    with open(os.path.join(d, fname), "w", newline="\n") as f:
                        f.write(content)
                for c in spec["cmds"][:-1]:
                    assert run(binary, d, c.split()[1:])[0] == 0
                args = spec["cmds"][-1].split()[1:]
                yf = [a for a in args if a.endswith(".yaml")][-1]
                text = open(os.path.join(d, yf)).read()
                lines = [l for l in text.split("\n") if not l.startswith("dynain_embed:")]
                lines.insert(0, "dynain_embed: %s" % val)
                with open(os.path.join(d, yf), "w", newline="\n") as f:
                    f.write("\n".join(lines))
                rc, out = run(binary, d, [mode, yf] if mode == "assemble" else args)
                ks = [f for f in os.listdir(d) if f.endswith(".k") and f not in spec["needs"]]
                dyn = [f for f in os.listdir(d) if f.endswith(".dynain")]
                embedded = any("*INITIAL_STRESS" in open(os.path.join(d, k), errors="replace").read() for k in ks)
                check("%-10s dynain_embed: %-4s — rc 0 · 덱 안에 *INITIAL_STRESS · .dynain 없음" % (mode, val),
                      rc == 0 and embedded and not dyn, (rc, dyn, last_error(out)))

        print("[⑥ dynain_embed 를 못 읽으면 assemble · 단독 op 모두 rc 1 · 아무것도 쓰지 않는다]")
        for op in DYNAIN_OPS:
            for val in ("maybe", "2"):
                rc, out, made = bad_dynain_case(binary, root, op, val)
                err = [l for l in out.splitlines() if "ERROR" in l and "dynain_embed" in l]
                check("%-28s dynain_embed: %-5s — rc 1 · 까닭 「dynain_embed」 · 새 파일 없음" % (op, val),
                      rc == 1 and err and not made, (rc, made, last_error(out)))

        print("[⑦ assemble 의 cnrb2solid — 고른 CNRB 만 바꾼다 · 없는 PID 는 rc 1]")
        deck = three_bolts()
        every = [200, 201, 202]
        for tag, lines, want in (
                ("one", "    target_pid: 201\n", [201]), ("quoted", "    target_pid: '201'\n", [201]), ("alias", "    pid: 202\n", [202]),
                ("list", "    target_pids: [200, 202]\n", [200, 202]), ("range", "    target_pids: [201-202]\n", [201, 202]),
                ("span", "    target_pid: 200-201\n", [200, 201]), ("block", "    target_pids:\n      - 200\n      - 202\n", [200, 202]),
                ("zero", "    target_pid: 0\n", every), ("all", "    target_pid: all\n", every), ("none", "", every)):
            rc, out, left, made, pn = cnrb_case(binary, root, tag, lines, deck)
            keep = [p for p in every if p not in want]
            check("%-6s %-34s — 볼트 %s · 남은 CNRB %s 와 그 PNODE 는 그대로" % (tag, " ".join(lines.split()), want, keep),
                  rc == 0 and made == want and left == keep and pn == [{200: 1, 201: 101, 202: 201}[p] for p in keep], (rc, left, made, pn, last_error(out)))
        for tag, lines, miss in (("m1", "    target_pid: 999\n", "999"), ("m2", "    target_pids: [200, 999, 998]\n", "998, 999"),
                                 ("m3", "    target_pid: -1\n", "-1"), ("m4", "    target_pid: 1\n", "1")):
            rc, out, left, _made, _pn = cnrb_case(binary, root, tag, lines, deck)
            check("%-6s %-34s — rc 1 · 출력 없음 · 없는 PID %s 만 말한다" % (tag, " ".join(lines.split()), miss),
                  rc == 1 and left is None and ("-1 은 파트 번호가 아니다" if miss == "-1" else "PID 인 CNRB 가 주 덱에 없습니다: %s —" % miss) in out, (rc, left, last_error(out)))
        # 고르지 않은 CNRB 가 바꾸는 CNRB 의 PNODE 를 함께 쓰면 그 PNODE 를 지울 수 없다(12-22 「같이 막는다」)
        rc, out, left, _made, _pn = cnrb_case(binary, root, "shared", "    target_pid: 200\n",
                                              deck.replace("%10d%10d%10d%10d" % (201, 0, 2, 101), "%10d%10d%10d%10d" % (201, 0, 2, 1)))
        check("고르지 않은 CNRB 201 이 PNODE 1 을 함께 쓴다 — rc 1 · 그 카드를 말한다", rc == 1 and left is None and
              "*CONSTRAINED_NODAL_RIGID_BODY: 지운 절점 1" in out, (rc, out[-300:]))
        # 고른 CNRB 가 인클루드 안에만 있으면 펼치라고 말하고, 펼치면 바꾼다
        i = deck.rindex("*CONSTRAINED_NODAL_RIGID_BODY")
        j = deck.index("*END", i)
        inc = {"c.k": "*KEYWORD\n" + deck[i:j] + "*END\n"}
        cut = deck[:i] + "*INCLUDE\nc.k\n" + deck[j:]
        rc, out, left, _made, _pn = cnrb_case(binary, root, "inc", "    target_pid: 202\n", cut, inc)
        rc2, out2, _left, made, _pn = cnrb_case(binary, root, "flat", "    target_pid: 202\n", cut, inc, head="flatten_includes: true\n")
        check("인클루드 안의 CNRB 202 — rc 1 · flatten_includes 안내 · 펼치면 그 볼트만", rc == 1 and left is None and "flatten_includes" in out and
              rc2 == 0 and made == [202], (rc, out[-300:], rc2, made, out2[-200:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("--- 실패 %d건 ---" % len(FAILS))
        for f in FAILS:
            print("  " + f)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
