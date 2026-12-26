#!/usr/bin/env python3
# 목록 칸을 여러 줄 꼴(대시 줄)로 적어도 한 줄 꼴과 같은 덱이 나오는지 op · 칸마다 잰다
"""**여러 줄 목록 칸** (2026-12-23).

왜 이 시험이 있나 — YAML 의 두 꼴

    keywords: ["*NODE", "*PART"]      keywords:
                                        - "*NODE"
                                        - "*PART"

은 같은 값이다. 단독 strip 은 둘 다 읽는데 assemble 의 strip 은 뒤 꼴을 빈 목록으로 읽어 rc 1 이었고, fillet 의 faces 는 말없이 모든 면을 깎았다(rc 0).
목록 칸이 있는 op 마다 한 줄 꼴 · 들여 쓴 꼴 · 키와 같은 열의 대시 · 따옴표와 주석이 낀 꼴이 바이트까지 같은 산출을 내는지, 그 칸을 뺀 산출과는 다른지
(칸이 정말 읽혔는지) 잰다. 항목이 홑 값이 아니면(빈 항목 · 키 · 겹친 목록) 말없이 다른 뜻이 되지 않고 rc 1 이다.

항목이 키 · 값 묶음인 목록(boundaries · rbe · loads · swaps · merge · layers · targets · material_cards …)도 대시를 키와 같은 열에 적은 꼴(PyYAML 의
기본 꼴)이 들여 쓴 꼴과 같은 산출을 내는지 본다. 단독 boundary · rbe 는 그 꼴을 통째로 버리고 rc 0 이었다.

assemble 의 operations 는 리더가 대시 줄을 한 번 더 다룬다(앞단이 고쳐 넘기지 못한 꼴 — 앵커 · 태그 뒤의 열 0 대시, 빈 항목, 목록 속 목록). 그 꼴마다 뜻을 잡아 둔다(2026-12-26).

usage: test_yaml_block_lists.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]
I10 = lambda *v: "".join("%10s" % x for x in v)
I8 = lambda *v: "".join("%8d" % x for x in v)
MAT = "*KEYWORD\n*MAT_ELASTIC\n" + I10(1, "2.0E-9", 2000.0, 0.25) + "\n*END\n"


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def deck():
    """2 × 2 × 2 상자 둘(PID 1 · 2) · 셸 판(PID 3) — 저마다 떨어져 있다"""
    nodes, solids, shells, n = [], [], [], 0
    for p in (1, 2):
        at = {}
        for k in range(3):
            for j in range(3):
                for i in range(3):
                    n += 1
                    at[i, j, k] = n
                    nodes.append("%8d%16.6f%16.6f%16.6f" % (n, 10.0 * (p - 1) + 2 * i, 2 * j, k))
        for q in range(8):
            i, j, k = q & 1, q >> 1 & 1, q >> 2
            c = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            solids.append(I8(100 * (p - 1) + q + 1, p, *[at[a, b, k + h] for h in (0, 1) for a, b in c]))
    at = {}
    for j in range(3):
        for i in range(3):
            n += 1
            at[i, j] = n
            nodes.append("%8d%16.6f%16.6f%16.6f" % (n, 2 * i, 2 * j, 20))
    for q in range(4):
        i, j = q & 1, q >> 1
        shells.append(I8(301 + q, 3, at[i, j], at[i + 1, j], at[i + 1, j + 1], at[i, j + 1]))
    o = ["*KEYWORD", "*CONTROL_TERMINATION", I10("0.001"), "*NODE"] + nodes + ["*ELEMENT_SOLID"] + solids + ["*ELEMENT_SHELL"] + shells
    for p in (1, 2, 3):
        o += ["*PART", "CLIP_%d" % p if p < 3 else "SHELL_3", I10(p, p, p)] + (["*SECTION_SOLID", I10(p, 1)] if p < 3 else ["*SECTION_SHELL", I10(3, 2, "1.0", 3), I10(*["0.5"] * 4)])
        o += ["*MAT_ELASTIC", I10(p, "1.0E-9", "1000.0", 0.3)]
    return "\n".join(o + ["*INITIAL_VELOCITY_GENERATION", I10(1, 2, "0.0", "0.0", "0.0", "-1.0"), I10("0.0"), "*END"]) + "\n"


# 이름 → (명령, 설정 — {L} 자리에 「키: 목록」, 키, 항목, 키의 열)
ASM = "base_model: m.k\noutput: o\noperations:\n"
ONE = "model: m.k\noutput: o.k\n"
AIM = "        select: direction\n        {L}\n"
CASES = {
    "assemble strip · keywords": ("assemble", ASM + "  - type: strip\n    {L}\n", "keywords", ['"*INITIAL_VELOCITY"', '"*CONTROL_TERMINATION"'], 4),
    "assemble fillet · faces": ("assemble", ASM + "  - type: fillet\n    target_pid: 1\n    radius: 0.3\n    {L}\n", "faces", ["z_max", "z_min"], 4),
    "assemble matswap · pids": ("assemble", ASM + "  - type: matswap\n    bundle: b.k\n    {L}\n", "pids", ["1", "2"], 4),
    "assemble matswap · mids": ("assemble", ASM + "  - type: matswap\n    bundle: b.k\n    {L}\n", "mids", ["1", "2"], 4),
    "assemble wrap · target_pid": ("assemble", ASM + "  - type: wrap\n    axis: z\n    tension: 1.0\n    {L}\n", "target_pid", ["1", "2"], 4),
    "assemble wrap · center": ("assemble", ASM + "  - type: wrap\n    target_pid: 1\n    axis: z\n    tension: 1.0\n    {L}\n", "center", ["-5.0", "0.0"], 4),
    "assemble refine · target_pids": ("assemble", ASM + "  - type: refine\n    ratio: 2\n    {L}\n", "target_pids", ["1", "2"], 4),
    "assemble contact · include": ("assemble", ASM + "  - type: contact\n    contacts:\n      - action: detect\n        tolerance: 25.0\n        auto_create: true\n        {L}\n", "include", ["CLIP_1", "CLIP_2"], 8),
    "assemble contact · exclude": ("assemble", ASM + "  - type: contact\n    contacts:\n      - action: detect\n        tolerance: 25.0\n        auto_create: true\n        {L}\n", "exclude", ["CLIP_1", "SHELL_3"], 8),
    "assemble contact slave · pids": ("assemble", ASM + "  - type: contact\n    contacts:\n      - action: create\n        type: automatic_surface_to_surface\n        slave:\n          {L}\n        master:\n          pid: 3\n", "pids", ["1", "2"], 10),
    "assemble load · direction": ("assemble", ASM + "  - type: load\n    loads:\n      - part: 1\n        mode: pressure\n        value: 1.0\n" + AIM, "direction", ["0", "0", "1"], 8),
    "assemble boundary · direction": ("assemble", ASM + "  - type: boundary\n    boundaries:\n      - part: 1\n        dof: xyz\n" + AIM, "direction", ["0", "0", "1"], 8),
    "assemble rbe · direction": ("assemble", ASM + "  - type: rbe\n    rbe:\n      - part: 1\n        type: rbe2\n" + AIM, "direction", ["0", "0", "1"], 8),
    "assemble iga · targets[].target_pids": ("assemble", ASM + "  - type: iga\n    targets:\n      - element_size: 2.0\n        {L}\n", "target_pids", ["1", "2"], 8),
    "strip · keywords": ("strip", ONE + "{L}\n", "keywords", ['"*INITIAL_VELOCITY"', '"*CONTROL_TERMINATION"'], 0),
    "wrap · target_pid": ("wrap", ONE + "axis: z\ntension: 1.0\n{L}\n", "target_pid", ["1", "2"], 0),
    "wrap · center": ("wrap", ONE + "target_pid: 1\naxis: z\ntension: 1.0\n{L}\n", "center", ["-5.0", "0.0"], 0),
    "iga · targets[].target_pids": ("iga", ONE + "targets:\n  - element_size: 2.0\n    {L}\n", "target_pids", ["1", "2"], 4),
    "load · direction": ("load", ONE + "loads:\n  - part: 1\n    mode: pressure\n    value: 1.0\n    select: direction\n    {L}\n", "direction", ["0", "0", "1"], 4),
    "boundary · direction": ("boundary", ONE + "boundaries:\n  - part: 1\n    dof: xyz\n    select: direction\n    {L}\n", "direction", ["0", "0", "1"], 4),
    "rbe · direction": ("rbe", ONE + "rbe:\n  - part: 1\n    type: rbe2\n    select: direction\n    {L}\n", "direction", ["0", "0", "1"], 4),
    "contact · include": ("contact", ONE + "contacts:\n  - action: detect\n    tolerance: 25.0\n    auto_create: true\n    {L}\n", "include", ["CLIP_1", "CLIP_2"], 4),
    "matswap · pids": ("matswap", ONE + "bundle: b.k\n{L}\n", "pids", ["1", "2"], 0),
    "ale · fsi_pids": ("ale", ONE + "ale_parts:\n  - pid: 1\n    material: water\n{L}\n", "fsi_pids", ["2", "3"], 0),
    "merge · pids": ("merge", ONE + "direction: z\nmerge:\n  - name: X\n    {L}\n", "pids", ["1"], 4),
    "extract-parts · parts": ("extract-parts", ONE + "{L}\n", "parts", ["1", "3"], 0),
    "applyfold · parts": ("applyfold", "model: m.k\ngroups: g.yaml\noutput: o\n", "parts", ["1", "2"], 4),
    "applyfold · axis": ("applyfold", "model: m.k\ngroups: g.yaml\noutput: o\n", "axis", ["1.0", "0.0", "0.0"], 4),
    "applyfold · pivot": ("applyfold", "model: m.k\ngroups: g.yaml\noutput: o\n", "pivot", ["1.0", "2.0", "0.0"], 4),
}
GROUP = {"parts": "[1, 2]", "angle": "30", "axis": "[0.0, 0.0, 1.0]", "pivot": "[1.0, 2.0, 0.0]", "slide": "0.0"}
FORMS = {
    "들여 쓴 줄": lambda items, ind: "".join("\n" + " " * (ind + 2) + "- " + x for x in items),
    "키와 같은 열": lambda items, ind: "".join("\n" + " " * ind + "- " + x for x in items),
    "따옴표 · 주석 · 빈 줄": lambda items, ind: "   # 목록" + "".join("\n\n" + " " * (ind + 2) + "# 항목\n" + " " * (ind + 2) + "- '" + x.strip('"') + "'   # 끝" for x in items),
}


def emit(data, own, ind=0):
    """자료 → YAML 줄. own 이면 목록의 대시를 키와 같은 열에, 아니면 두 칸 들여 적는다"""
    out, col = [], ind if own else ind + 2
    for k, v in data.items():
        if not isinstance(v, (list, dict)):
            out.append(" " * ind + "%s: %s" % (k, v))
            continue
        out.append(" " * ind + k + ":")
        if isinstance(v, dict):
            out += emit(v, own, ind + 2)
            continue
        for x in v:
            if isinstance(x, dict):
                rows = emit(x, own, col + 2)
                out += [" " * col + "- " + rows[0][col + 2:]] + rows[1:]
            elif "\n" in str(x):
                out += [" " * col + "- |"] + [" " * (col + 4) + l for l in x.splitlines()]
            else:
                out.append(" " * col + "- %s" % x)
    return out


CARD = "*MAT_ELASTIC\n$#     mid        ro         e        pr\n     @MID@    2.0E-9    1500.0      0.30"
DIR = {"select": "direction", "direction": [0, 0, 1]}
asm = lambda op: ("assemble", {"base_model": "m.k", "output": "o", "operations": [op]})
one = lambda cmd, **kw: (cmd, dict({"model": "m.k", "output": "o.k"}, **kw))
# 이름 → (명령, 자료, 산출에 새로 있어야 할 글)
ITEMS = {
    "boundary · boundaries": one("boundary", boundaries=[dict(part=1, dof="xyz", **DIR), dict(part=2, dof="z", **DIR)]) + ("*BOUNDARY_SPC",),
    "load · loads": one("load", loads=[dict(part=1, mode="pressure", value=1.0, **DIR)]) + ("*LOAD_SEGMENT",),
    "rbe · rbe": one("rbe", rbe=[dict(part=1, type="rbe2", **DIR)]) + ("*CONSTRAINED_NODAL_RIGID_BODY",),
    "contact · contacts": one("contact", contacts=[dict(action="create", type="automatic_surface_to_surface", slave={"pids": [1, 2]}, master={"pid": 3})]) + ("*CONTACT_AUTO",),
    "matswap · swaps": one("matswap", swaps=[{"bundle": "b.k", "pids": [1, 2]}]) + ("0.25",),
    "merge · merge": one("merge", direction="z", pid_refs="warn", merge=[{"pids": [1], "name": "LAYER_A"}, {"pids": [2], "name": "LAYER_B"}]) + ("LAYER_B",),
    "ale · ale_parts": one("ale", ale_parts=[{"pid": 1, "material": "water"}], fsi_pids=[2, 3]) + ("*ALE_MULTI",),
    "assemble · restack layers": asm({"type": "restack", "pid_refs": "warn", "target_pid": 1, "direction": "z", "element_type": "solid", "layers": [
        {"thickness": 1.0, "material_card": "|\n" + "\n".join(" " * 12 + l for l in CARD.replace("@MID@", "   %2d" % m).splitlines())} for m in (71, 72)]}) + ("   71",),
    "assemble · iga targets": asm({"type": "iga", "targets": [{"element_size": 2.0, "target_pids": [1, 2]}]}) + ("*IGA",),
    "assemble · offset material_cards": asm({"type": "offset", "source_pid": 1, "thickness": 2.0, "offset_direction": "+z", "num_layers": 2, "connection_mode": "tied", "new_pid": 10,
                                             "material_cards": [CARD, CARD.replace("1500.0", "1700.0")]}) + ("1700.0",),
    "assemble · boundary boundaries": asm({"type": "boundary", "boundaries": [dict(part=1, dof="xyz", **DIR)]}) + ("*BOUNDARY_SPC",),
}


HEAD = "base_model: m.k\noutput: o\n"
ITEM = lambda ind, dash="- ": " " * ind + dash + "type: elform\n" + " " * (ind + 2) + "target_pid: 1\n" + " " * (ind + 2) + "target_elform: 2\n"
# operations 의 대시 꼴 → (설정, 기본 꼴과 같은 산출이어야 하나 — 아니면 rc 1)
DASHES = {
    "열 0 대시": (HEAD + "operations:\n" + ITEM(0), True),
    "앵커 뒤 열 0 대시": (HEAD + "operations: &ops\n" + ITEM(0), True),
    "태그 뒤 열 0 대시": (HEAD + "operations: !!seq\n" + ITEM(0), True),
    "앵커 뒤 들여 쓴 대시": (HEAD + "operations: &ops\n" + ITEM(2), False),
    "대시만 있는 줄": (HEAD + "operations:\n  -\n    type: elform\n    target_pid: 1\n    target_elform: 2\n", True),
    "열 0 의 대시만 있는 줄": (HEAD + "operations:\n-\n  type: elform\n  target_pid: 1\n  target_elform: 2\n", True),
    "대시만 있는 줄 · 주석 · 빈 줄": (HEAD + "operations:\n  -   # 첫 항목\n    # 설명\n\n    type: elform\n    target_pid: 1\n    target_elform: 2\n", True),
    "빈 항목 뒤 항목": (HEAD + "operations:\n  -\n" + ITEM(2), True),
    "항목 뒤 빈 항목": (HEAD + "operations:\n" + ITEM(2) + "  -\n", True),
    "빈 항목뿐": (HEAD + "operations:\n  -\n", False),
    "목록 속 목록": (HEAD + "operations:\n  -\n" + ITEM(4), False),
    "한 줄에 적은 목록 속 목록": (HEAD + "operations:\n" + ITEM(2, "- - "), False),
}


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="ybl_")

    def run(cmd, text, group=None, m=deck()):
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        for n, t in (("m.k", m), ("b.k", MAT), ("c.yaml", text), ("g.yaml", group)):
            if t:
                open(os.path.join(d, n), "w", encoding="utf-8").write(t)
        p = subprocess.run([b, cmd, "c.yaml"], capture_output=True, text=True, timeout=120, cwd=d, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        made = {f: re.sub(rb"\$ Date: [^\r\n]*", b"", open(os.path.join(d, f), "rb").read())   # 머리의 날짜는 초마다 다르다
                for f in sorted(os.listdir(d)) if f not in ("m.k", "b.k", "c.yaml", "g.yaml")}
        return p.returncode, made, p.stdout + p.stderr

    def cfg(case, value):
        """value — 키 뒤에 붙일 글(None 이면 키를 뺀다)"""
        cmd, text, key, items, ind = case
        if cmd == "applyfold":
            rows = [(k, v if k != key else value) for k, v in GROUP.items() if k != key or value is not None]
            return cmd, text, "groups:\n  - id: 1\n" + "".join("    %s:%s\n" % (k, v if v[:1] in ("\n", " ") else " " + v) for k, v in rows)
        return cmd, text.replace("{L}", key + ":" + value) if value is not None else re.sub(r"\n *\{L\}\n", "\n", text), None

    try:
        for name, case in CASES.items():
            cmd, text, key, items, ind = case
            flat = run(*cfg(case, " [" + ", ".join(items) + "]"))
            gone = run(*cfg(case, None))
            check("%s — 한 줄 꼴이 읽힌다(칸을 뺀 것과 다르다)" % name, flat[0] == 0 and flat[1] and flat[1] != gone[1], (flat[0], gone[0], flat[2][-500:]))
            for form, make in FORMS.items():
                got = run(*cfg(case, make(items, ind)))
                check("%s — %s = 한 줄 꼴" % (name, form), got[:2] == flat[:2], (got[0], [k for k in got[1]], [l for l in got[2].splitlines() if "[ERROR]" in l or "[WARN]" in l][:3]))
        for name, (cmd, data, needle) in ITEMS.items():
            deep, flush = (run(cmd, "\n".join(emit(data, own)) + "\n") for own in (False, True))
            text = b"".join(deep[1].values()).decode("utf-8", "replace")
            check("%s — 들여 쓴 대시로 돈다" % name, deep[0] == 0 and needle in text and needle not in deck(), (deep[0], deep[2][-500:]))
            check("%s — 키와 같은 열의 대시 = 들여 쓴 대시" % name, flush[:2] == deep[:2], (flush[0], list(flush[1]), flush[2][-400:]))
        base = run("assemble", HEAD + "operations:\n" + ITEM(2))
        for name, (text, good) in DASHES.items():
            got = run("assemble", text)
            err = [l for l in got[2].splitlines() if "[ERROR]" in l]
            check("operations · %s — %s" % (name, "들여 쓴 대시와 같은 산출" if good else "rc 1 · 까닭 한 줄 · 산출 없음"),
                  base[0] == 0 and (got[:2] == base[:2] and not err if good else got[0] == 1 and not got[1] and len(err) == 1), (got[0], list(got[1]), err))
        # 한 낱말
        for way in ("assemble", "contact"):
            for key in ("include", "exclude"):
                case = CASES["assemble contact · " + key if way == "assemble" else "contact · include"]
                scope = "    {L}\n" if key == "include" or way == "assemble" else "    scope: all\n    {L}\n"   # 단독의 exclude 는 scope 에서 뺀다
                case = (case[0], case[1].replace("    {L}\n", scope), key) + case[3:]
                word, lst = run(*cfg(case, " CLIP_1")), run(*cfg(case, " [CLIP_1]"))
                check("%s contact · %s: 한 낱말 = 한 칸 목록" % (way, key), word[0] == 0 and word[:2] == lst[:2] and word[1] != run(*cfg(case, None))[1], (word[0], word[2][-300:]))
        # 이름에 쉼표가 든 항목은 한 항목으로 남는다
        odd = deck().replace("CLIP_1", "CLIP, SHELL")   # 쉼표에서 갈리면 SHELL 이 PID 3 까지 고른다
        case = CASES["assemble contact · include"]
        cmd, text, _ = cfg(case, "\n          - \"CLIP, SHELL\"")
        a = run(cmd, text, m=odd)
        cmd, text, _ = cfg(case, " [\"CLIP, SHELL\"]")
        c = run(cmd, text, m=odd)
        cmd, text, _ = cfg(case, " [CLIP, SHELL]")   # 갈리면 세 파트를 다 골라 2 · 3 의 쌍까지 든다
        w = run(cmd, text, m=odd)
        check("쉼표가 든 항목도 한 항목이다", a[0] == 0 and a[:2] == c[:2] and b"*CONTACT" in b"".join(a[1].values()) and a[1] != w[1], (a[0], w[0], a[2][-400:]))
        # cclip 의 자동 찾기 낱말 — 낱말이 맞지 않으면 기본 낱말로 돌아가지 않는다
        clip = lambda v: ("cclip", ONE + "clips:\n  - auto: true\n    keywords:%s\n" % v)
        for word in ("NO_SUCH", "CLIP_1"):
            a, c = run(*clip(" [%s]" % word)), run(*clip("\n      - %s" % word))
            say = lambda r: [l for l in r[2].splitlines() if "[ERROR]" in l or "[WARN]" in l]
            check("cclip · keywords(%s) — 여러 줄 = 한 줄" % word, a[:2] == c[:2] and say(a) == say(c), (a[0], c[0], say(a), say(c)))
        # 홑 값이 아닌 항목 — 말없이 다른 뜻이 되지 않는다
        for name in ("assemble strip · keywords", "assemble fillet · faces", "strip · keywords", "wrap · center", "applyfold · axis", "assemble iga · targets[].target_pids"):
            case = CASES[name]
            pad = "\n" + " " * (case[4] + 2)
            for what, bad in (("빈 항목", pad + "- " + case[3][0] + pad + "-"), ("키", pad + "- " + case[3][0] + pad + "- a: 1"), ("겹친 목록", pad + "- [" + case[3][0] + "]"), ("열이 다른 대시", pad + "- " + case[3][0] + pad[:-1] + "- " + case[3][1])):
                got = run(*cfg(case, bad))
                err = " ".join(l for l in got[2].splitlines() if "[ERROR]" in l)
                check("%s — %s: rc 1 · 출력 없음 · 줄과 칸 이름" % (name, what), got[0] == 1 and not got[1] and case[2] in err and "번째 줄" in err, (got[0], list(got[1]), got[2][-400:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d (OK %d)" % (len(FAILS), N[0] - len(FAILS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
