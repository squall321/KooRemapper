#!/usr/bin/env python3
# 설정의 매핑 키 차례와 목록 대시 꼴이 산출을 바꾸지 않는지 — 목록을 받는 op 전부를 단독과 assemble 로 잰다
"""**설정 키의 차례** (2026-12-23).

왜 이 시험이 있나 — YAML 매핑의 키 차례는 뜻이 없는데, 리더 몇이 목록 항목의 첫 줄(대시 줄)에서 정한 키만 읽었다.
  · squeeze · update 의 parts     — 대시 줄의 pid 말고는 버렸다(`- eps_x: -0.01` 의 그 변형률 · rc 0)
  · assemble iga 의 targets       — 대시 줄의 element_size · ir · pr …를 버렸다(rc 0 · 플랫폼의 키 차례로는 ir · pr 이 맨 앞이다)
  · assemble matdb 의 materials   — 대시 줄의 mat_type · thermal 을 버렸다(rc 0)
  · 단독 indent                   — `shape:` 뒤의 `type: indent` 를 모양 이름으로 읽었다(rc 1)
  · assemble                      — 항목의 첫 키가 `type` 이 아니면 rc 1
  · 단독 contact 의 convert       — action 보다 앞에 온 facing 을 버려 마주 보지 않는 면까지 세그먼트로 넣었다(rc 0)
  · 대시만 있는 줄                — 단독 boundary · rbe · matdb 와 assemble load · boundary · rbe · matdb 는 그 항목을 버리고 rc 0,
                                    단독 cclip · squeeze · iga · load 는 rc 1

항목마다 키 차례를 하나씩 돌려 어느 키든 대시 줄에 오게 하고, 사전순 · 길이 다음 바이트순(JSONB) · 거꾸로 · 대시와 키가 같은 열 · 대시만
있는 줄로도 바꿔, 산출 파일 모두가 적은 차례의 것과 바이트까지 같은지 본다.

usage: test_config_key_order.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-500:]))


def deck():
    """솔리드 파트 셋(1 ~ 3 · z 로 쌓음) · 셸 파트 둘(4 · 5) · 접촉 하나"""
    ids, nodes, solid, shell, e = {}, [], [], [], 0

    def n(*c):
        if c not in ids:
            ids[c] = len(ids) + 1
            nodes.append("%8d%16.6f%16.6f%16.6f" % ((ids[c],) + c))
        return ids[c]
    for p in (1, 2, 3):
        for i in range(3):
            for j in range(3):
                e, z = e + 1, p - 1.0
                q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                solid.append("%8d%8d" % (e, p) + "".join("%8d" % n(x, y, w) for w in (z, z + 1) for x, y in q))
    for p in (4, 5):
        for i in range(3):
            for j in range(3):
                e, a = e + 1, 10 * (p - 3) + i
                shell.append("%8d%8d" % (e, p) + "".join("%8d" % n(x, y, 0.0) for x, y in ((a, j), (a + 1, j), (a + 1, j + 1), (a, j + 1))))
    o = ["*KEYWORD", "*NODE"] + nodes + ["*ELEMENT_SOLID"] + solid + ["*ELEMENT_SHELL"] + shell
    for p in range(1, 6):
        o += ["*PART", "PART%d" % p, "%10d%10d%10d" % (p, 1 if p < 4 else 2, p), "*MAT_ELASTIC", "%10d%10.3E%10.1f%10.3f" % (p, 7.85e-9 * p, 1000.0 * p, 0.3)]
    o += ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SHELL", "%10d%10d" % (2, 2), "%10.3f" % 0.1 * 4]
    o += ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", "%10dC1" % 7, "%10d%10d%10d%10d" % (1, 2, 3, 3), "%10.2f" % 0.1, ""]
    return "\n".join(o + ["*END"]) + "\n"


CARD = "*MAT_ELASTIC\n         1 7.85E-09  210000.0       0.3"
CARD2 = "*MAT_ELASTIC\n         1 2.70E-09   70000.0      0.33"
UP, DOWN = "[0, 0, 1]", "[0, 0, -1]"
# 목록을 받는 op — (목록 키, 항목들, 목록 옆 키, assemble 에서도 받는가)
LISTS = {
    "squeeze": ("parts", [{"pid": 1, "eps_x": -0.01, "eps_y": -0.02, "eps_z": 0.03}, {"pid": 2, "eps_x": -0.04, "eps_z": 0.05}, {"pid": 3, "swelling": 0.1}],
                {"material": {"E": 1000.0, "nu": 0.3}, "relax": {"level": 2, "mode": "explicit"}}, False),
    "iga": ("targets", [{"target_pid": 1, "element_size": 1.0, "bbox_scale": 1.1, "pr": 2}, {"target_pid": 3, "element_size": 2.0, "ir": 0, "ps": 2}], {}, True),
    "restack": ("layers", [{"thickness": 0.4, "num_elements": 2, "title": "LA", "material_card": CARD, "element_type": "solid"},
                           {"thickness": 0.6, "num_elements": 1, "title": "LB", "material_card": CARD2, "pid": 77}], {"target_pid": 2, "direction": "z"}, True),
    "matdb": ("materials", [{"match": "SUS304", "mid": 1, "mat_type": "MAT_RIGID"}, {"match_part": "PART3", "match": "Al6061", "thermal": "true"}], {}, True),
    "matswap": ("swaps", [{"bundle": "b1.k", "pid": 1}, {"bundle": "b2.k", "mids": "[2, 3]"}], {}, False),
    "load": ("loads", [{"part": 3, "mode": "pressure", "value": 2.0, "select": "direction", "direction": UP, "angle": 30, "curve": ["[0, 0]", "[0.1, 1]"]},
                       {"part": 1, "mode": "force", "value": 5.0, "select": "direction", "direction": DOWN, "curve": ["[0, 0]", "[0.2, 3]"]}], {}, True),
    "boundary": ("boundaries", [{"part": 1, "dof": "xyz", "select": "direction", "direction": DOWN, "angle": 30},
                                {"part": 3, "dof": "x", "select": "direction", "direction": UP}], {}, True),
    "rbe": ("rbe", [{"part": 3, "type": "rbe2", "mode": "spider", "select": "direction", "direction": UP, "angle": 30},
                    {"part": 1, "type": "rbe3", "mode": "spider", "select": "direction", "direction": DOWN}], {}, True),
    "contact": ("contacts", [{"action": "create", "type": "tied_surface_to_surface", "title": "T1", "slave": {"pid": 1, "as_segment": "true"}, "master": {"pid": 2}, "friction": 0.2},
                             {"action": "detect", "scope": "pid", "include": "[1, 2, 3]", "tolerance": 0.01, "auto_create": "true", "contact_type": "auto"}], {}, True),
    "merge": ("merge", [{"pids": "[1, 2]", "name": "M12"}], {"direction": "z", "pid_refs": "warn"}, False),
    "ale": ("ale_parts", [{"pid": 1, "material": "air"}, {"pid": 2, "material": "water"}], {}, False),
}
# operations 항목 하나 — 단독과 assemble 이 같은 항목을 받는다
ITEMS = {
    "indent": {"type": "indent", "target_pid": 3, "plane": "xy", "direction": "-z", "depth": 0.2, "r1": 0.5, "r2": 0.8,
               "shape": {"type": "polygon", "points": ["[0, 0]", "[2, 0]", "[2, 2]", "[0, 2]"]}, "bottom_ratio": 0.4},
    "bend": {"type": "bend", "target_pid": 3, "plane": "xy", "mode": "deform", "source": "formula", "expression": "0.001*x1*x1"},
    "offset": {"type": "offset", "source_pid": 4, "new_pid": 40, "thickness": 0.5, "num_layers": 2, "offset_direction": "+normal",
               "element_type": "solid", "connection_mode": "tied", "material_card": CARD, "part_title": "OFFP"},
    "elform": {"type": "elform", "target_elform": 2, "target_pids": "[1, 2]"},
    "disconnect": {"type": "disconnect", "mode": "full", "target_pids": "[1]", "failure_strain": 0.1},
    "refine": {"type": "refine", "ratio": 2, "target_pids": "[1]"},
}


def yaml(o, col=0, own=False, bare=False):
    """매핑을 줄로 — own 이면 대시를 키와 같은 열에, bare 면 대시만 있는 줄 다음에 키를 적는다"""
    out, p = [], " " * col
    for k, v in o.items():
        if isinstance(v, dict):
            out += [p + k + ":"] + yaml(v, col + 2, own, bare)
        elif isinstance(v, list):
            out.append(p + k + ":")
            d = col if own else col + 2
            for x in v:
                if not isinstance(x, dict):
                    out.append(" " * d + "- " + x)
                    continue
                item = yaml(x, d + 2, own, bare)
                out += [" " * d + "-"] + item if bare else [" " * d + "- " + item[0][d + 2:]] + item[1:]
        elif isinstance(v, str) and "\n" in v:
            out += [p + k + ": |"] + [p + "  " + t for t in v.split("\n")]
        else:
            out.append("%s%s: %s" % (p, k, v))
    return out


def order(o, key):
    if isinstance(o, list):
        return [order(x, key) for x in o]
    return {k: order(o[k], key) for k in key(list(o))} if isinstance(o, dict) else o


def turn(o, r):
    """항목마다 키를 r 칸 돌린다 — 목록 항목의 매핑만"""
    if isinstance(o, dict):
        return {k: ([{q: turn(x[q], r) for q in (list(x)[r % len(x):] + list(x)[:r % len(x)])} if isinstance(x, dict) else x for x in v]
                    if isinstance(v, list) else turn(v, r)) for k, v in o.items()}
    return o


def widest(o):
    if isinstance(o, dict):
        return max([0] + [max([0] + [max(len(x), widest(x)) for x in v if isinstance(x, dict)]) if isinstance(v, list) else widest(v) for v in o.values()])
    return 0


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="cko_")
    inputs = {"m.k": deck(), "b1.k": "*KEYWORD\n" + CARD + "\n*END\n", "b2.k": "*KEYWORD\n" + CARD2 + "\n*END\n"}

    def run(op, lines):
        w = os.path.join(d, "w")   # 늘 같은 폴더 이름 — 덱 머리에 경로가 적혀도 같다
        shutil.rmtree(w, ignore_errors=True)
        os.makedirs(w)
        for f, t in list(inputs.items()) + [("c.yaml", "\n".join(lines) + "\n")]:
            with open(os.path.join(w, f), "w") as h:
                h.write(t)
        r = subprocess.run([b, op] + (["m.k", "c.yaml", "o"] if op == "squeeze" else ["c.yaml"]), cwd=w, capture_output=True, text=True, timeout=120)
        out = {f: "\n".join(x for x in open(os.path.join(w, f)).read().split("\n") if "Date" not in x and "Generated" not in x)
               for f in sorted(os.listdir(w)) if f not in inputs and f != "c.yaml"}
        return r.returncode, out, r.stdout + r.stderr

    def sweep(name, op, cfg):
        base = run(op, yaml(cfg))
        check("%s — 적은 차례로 돈다(rc 0 · 산출 있음)" % name, base[0] == 0 and base[1], base[2])
        forms = [("%d 칸 돌림" % r, yaml(turn(cfg, r))) for r in range(1, widest(cfg))]
        forms += [("사전순", yaml(order(cfg, sorted))), ("길이 다음 바이트순", yaml(order(cfg, lambda k: sorted(k, key=lambda s: (len(s), s))))),
                  ("거꾸로", yaml(order(cfg, lambda k: k[::-1]))), ("대시가 키와 같은 열", yaml(cfg, own=True)), ("대시만 있는 줄", yaml(cfg, bare=True)),
                  ("대시만 있는 줄 다음에 빈 줄 · 주석", [y for x in yaml(cfg, bare=True) for y in ([x, "", "# pid: 9"] if x.strip() == "-" else [x])]),
                  ("거꾸로 · 대시만", yaml(order(cfg, lambda k: k[::-1]), bare=True)), ("같은 열 · 대시만", yaml(cfg, own=True, bare=True))]
        forms += [("대시만 있는 줄 · %d 칸 돌림" % r, yaml(turn(cfg, r), bare=True)) for r in range(1, widest(cfg))]
        for f, lines in forms:
            r = run(op, lines)
            check("%s — %s" % (name, f), r[:2] == base[:2], "rc %d → %d · %s" % (base[0], r[0], r[2]))

    try:
        for op, (key, items, side, asm) in LISTS.items():
            print("\n== %s ==" % op)
            cfg = {"model": "m.k", "output": "o.k"} if op != "squeeze" else {}
            if op in ("restack", "iga"):
                cfg["operations"] = [dict({"type": op}, **dict(side, **{key: items}))]
            else:
                cfg.update(side, **{key: items})
            sweep(op, op, cfg)
            if asm:
                k = "actions" if op == "contact" else key
                sweep("assemble " + op, "assemble", {"base_model": "m.k", "output": "o.k", "operations": [dict({"type": op}, **dict(side, **{k: items})), {"type": "elform", "target_elform": 2, "target_pid": 1}]})
        for op, item in ITEMS.items():
            print("\n== %s ==" % op)
            sweep(op, op, {"model": "m.k", "output": "o.k", "operations": [item]})
            sweep("assemble " + op, "assemble", {"base_model": "m.k", "output": "o.k", "operations": [item]})

        print("\n== contact — 있는 접촉을 바꾸는 항목 ==")
        sweep("contact convert", "contact", {"model": "m.k", "output": "o.k", "contacts": [
            {"action": "convert", "contact_index": 0, "slave_to": "segment", "master_to": "segment", "facing": "true", "tolerance": 0.1, "normal_angle": 45},
            {"action": "modify", "contact_index": 0, "friction": 0.4, "soft": 1}]})

        cv = ["model: m.k", "output: o.k", "contacts:", "  - action: convert", "    contact_index: 0", "    slave_to: segment", "    master_to: segment"]
        a, z, off = [run("contact", cv + x) for x in (["    facing: true"], ["    slave:", "      pid: 1", "    facing: true"], [])]
        check("convert 의 facing 은 slave 묶음 뒤에 와도 항목의 것이다", a[:2] == z[:2] and a[0] == 0 and a[1] != off[1], z[2])
        side = ["{ pid: 1, as_segment: true, facing: true }", "{ pid: 2, as_segment: true, facing: true }"]
        a, z = [run("contact", ["model: m.k", "output: o.k", "contacts:", "  - action: create", "    type: tied"] + x) for x in
                (["    slave: " + side[0], "    master: " + side[1]], ["    slave:", "      facing: true", "      pid: 1", "      as_segment: true", "    master:", "      pid: 2", "      as_segment: true", "      facing: true"])]
        off = run("contact", ["model: m.k", "output: o.k", "contacts:", "  - action: create", "    type: tied"] + [("    slave: " if i == 0 else "    master: ") + x.replace(", facing: true", "") for i, x in enumerate(side)])
        check("create 의 slave · master 아래 facing 은 그 면의 것이다", a[:2] == z[:2] and a[0] == 0 and a[1] != off[1], z[2])

        print("\n== 대시와 키 사이가 한 칸 · 카드 글 안의 줄 ==")
        r = run("boundary", ["model: m.k", "output: o.k", "boundaries:", "  -", "   part: 1", "   dof: xyz"])
        check("대시보다 한 칸만 들여 쓴 키는 rc 1 과 줄 번호", r[0] == 1 and "5번째 줄" in r[2] and "o.k" not in r[1], r[2])
        two = {"base_model": "m.k", "output": "o.k", "operations": [{"type": "elform", "target_elform": 2, "target_pid": 1}, {"target_elform": 3, "target_pid": 2, "type": "elform"}]}
        a, z = run("assemble", yaml(two)), run("assemble", [y for x in yaml(two) for y in ([x] if not x.startswith("  -") else ["# type: bend", x])])
        check("맨 앞 열의 주석이 낀 operations — 뒤 항목의 type 이 첫 키가 아니어도 같다", a[:2] == z[:2] and a[0] == 0 and "o.k" in a[1], z[2])
        off = dict(ITEMS["offset"])
        off["material_card"] = CARD + "\n$ type: hex20\n-\n$ x: 1"
        lines = yaml({"model": "m.k", "output": "o.k", "operations": [{"thickness": off.pop("thickness"), **off}]})
        a, z = run("offset", lines), run("offset", yaml({"model": "m.k", "output": "o.k", "operations": [dict(off, thickness=0.5)]}))
        check("카드 글 안의 `type:` 줄 · 대시 줄은 설정으로 읽지 않는다", a[:2] == z[:2] and a[0] == 0 and "$ type: hex20" in a[1].get("o.k", ""), a[2])
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS[:60]:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
