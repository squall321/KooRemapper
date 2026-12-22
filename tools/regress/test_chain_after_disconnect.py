#!/usr/bin/env python3
# 같은 assemble 에서 disconnect 뒤에 이어 도는 처리 — 나눈 연결을 못 읽는 것은 rc 1 로 멈추고, 읽는 것은 두 걸음과 같은지 보는 회귀 시험(사용자 결정 12-22)
"""disconnect 뒤 이어 돌림(2026-12-22 · 사용자 결정 「파일을 쓰지 않고 「assemble 을 둘로 나눠 돌리라」 고 안내한다」).

왜 이 시험이 있나.

  disconnect mefem · czm(과 `_ORTHO` 를 떼는 full)은 나눈 연결을 쓰기 표에만 적고, 뒤 처리는 덱의 원 연결을 읽었다. 그래서 한 실행에서 이어 돌리면
  나눈 면이 도로 붙거나(hex20 · refine · elform 올림), 맞닿은 파트의 절점을 옮기거나(squeeze · bend · warpage · fillet · indent), 남의 절점을 묶은
  하중 · 구속 · 접촉(load · boundary · rbe · contact)이 rc 0 으로 나왔다. 결정 — 그 처리들은 offset · restack 뒤와 같은 글로 rc 1, 두 걸음과 같은
  처리는 그대로.

덱 — 육면체 · 사면체 판 셋을 z 로 쌓고(PID 1 · 2 · 3 — 면을 나눠 쓴다) 떨어진 판 하나(PID 4). 셸은 같은 절점을 쓰는 판 둘(PID 1 · 2). 가장 낮은 PID 가
원 절점을 지니므로 PID 1 은 나누지 않은 요소, 2 · 3 은 나눈 요소다.
  R ★거절 — 한 번에 rc 1 · 「<op>: 같은 실행의 앞 op(disconnect …)이 절점을 나눈 요소 …」 · 산출 없음 · 있던 산출은 그대로. 안내대로 둘로 나누면(앞
    산출이 다음 base_model) rc 0 이고 나눈 면이 붙지 않은 채다
  S 같다 — 한 번에 · 두 걸음이 같은 덱(요소 자리 · 쓰인 절점 · 고아 수 · 그 밖 카드)
  O — `_ORTHO` 덱의 disconnect full target_pids: [1, 2] 가 고아 절점을 남기지 않는다

usage: test_chain_after_disconnect.py <KooRemapper 바이너리>
"""
import importlib.util
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("more", os.path.join(HERE, "test_chain_more_ops.py"))
T = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(T)
MV, CA, REPO, run, write = T.MV, T.CA, T.REPO, T.run, T.write
check, FAILS, OKS = T.check, T.FAILS, T.OKS
N = 3


def cards_of(pids, section):
    L = []
    for p in pids:
        L += ["*PART", "p%d" % p, "%10d%10d%10d" % (p, p, p)] + section(p)
        L += ["*MAT_ELASTIC", "%10d%10s%10s%10s" % (p, "7.85e-9", "210000.0", "0.3")]
    return L


def solids(tet=False, ortho=False):
    """PID 1 · 2 · 3 — 3 x 3 판을 z 로 쌓은 것 · PID 4 — 떨어진 판. 세트 101(z = 2 면의 절점) · 100(z = 3 면의 세그먼트)."""
    L, nid = ["*KEYWORD", "*NODE"], {}
    for z in (0, 1, 2, 3, 6, 7):
        for y in range(N + 1):
            for x in range(N + 1):
                nid[x, y, z] = len(nid) + 1
                L.append("%8d%16.6f%16.6f%16.6f" % (nid[x, y, z], x, y, z))
    L.append("*ELEMENT_SOLID" + ("_ORTHO" if ortho else ""))
    e = 0
    for p, z in ((1, 0), (2, 1), (3, 2), (4, 6)):
        for y in range(N):
            for x in range(N):
                a, b, c, d, i, j, k, h = [nid[x + s, y + t, z + u] for u in (0, 1) for s, t in ((0, 0), (1, 0), (1, 1), (0, 1))]
                six = ((a, b, c, k), (a, c, d, k), (a, d, h, k), (a, h, i, k), (a, i, j, k), (a, j, b, k))
                for con in ([q + (q[3],) * 4 for q in six] if tet else [(a, b, c, d, i, j, k, h)]):
                    e += 1
                    L.append("%8d%8d" % (e, p) + "".join("%8d" % n for n in con))
                    if ortho:
                        L += ["%16.6f%16.6f%16.6f" % (1, 0, 0), "%16.6f%16.6f%16.6f" % (0, 1, 0)]
    L += cards_of((1, 2, 3, 4), lambda p: ["*SECTION_SOLID", "%10d%10d" % (p, 10 if tet else 1)])
    mid = [nid[x, y, 2] for y in range(N + 1) for x in range(N + 1)]
    L += ["*SET_NODE_LIST", "%10d" % 101] + ["".join("%10d" % n for n in mid[i:i + 8]) for i in range(0, len(mid), 8)]
    L += ["*SET_SEGMENT", "%10d" % 100]
    L += ["".join("%10d" % nid[x + s, y + t, 3] for s, t in ((0, 0), (1, 0), (1, 1), (0, 1))) for y in range(N) for x in range(N)]
    return "\n".join(L + ["*END", ""])


def shells():
    """PID 1 · 2 — 같은 절점 넷을 함께 쓰는 셸 판 둘 · PID 4 — 떨어진 셸 판."""
    L, nid = ["*KEYWORD", "*NODE"], {}
    for z in (0, 5):
        for y in range(N + 1):
            for x in range(N + 1):
                nid[x, y, z] = len(nid) + 1
                L.append("%8d%16.6f%16.6f%16.6f" % (nid[x, y, z], x, y, z + 0.02 * x * x))
    L.append("*ELEMENT_SHELL")
    e = 0
    for p, z in ((1, 0), (2, 0), (4, 5)):
        for y in range(N):
            for x in range(N):
                e += 1
                L.append("%8d%8d" % (e, p) + "".join("%8d" % nid[x + s, y + t, z] for s, t in ((0, 0), (1, 0), (1, 1), (0, 1))))
    L += cards_of((1, 2, 4), lambda p: ["*SECTION_SHELL", "%10d%10d%10s%10d" % (p, 2, "1.0", 3), "%10s" % "0.1" * 4])
    return "\n".join(L + ["*END", ""])


def disc(mode, pid="0"):
    return "  - type: disconnect\n    mode: %s\n    target_pid: %s\n" % (mode, pid) + ("" if mode == "full" else "    failure_strain: 0.085\n")


def ops(P):
    """처리 이름 → YAML 항목. 앞의 것은 test_chain_more_ops 의 표 그대로."""
    o = {n: T.B(n, P) for n in ("squeeze", "restack", "boundary", "load", "rbe", "replace", "bend", "bendS", "formstrain", "iga", "warpage",
                                "warpageD", "wrap", "hfdamp", "strip", "stripN", "contactP", "contactD", "contactF", "update", "matswap", "generate")}
    t = "    target_pid: %d\n" % P
    up = "        direction: [0, 0, %d]\n        angle: 5\n"
    for n, v in (("hex20", ""), ("tet10", ""), ("quad8", ""), ("refine", "    ratio: 2\n"), ("split", "    divisions: 2\n    direction: z\n"),
                 ("fillet", "    radius: 0.2\n    pid_refs: warn\n")):
        o[n] = "  - type: %s\n" % n + t + v
    for e in ("1", "2", "13", "16", "17", "23"):
        o["elform" + e] = "  - type: elform\n" + t + "    target_elform: %s\n" % e
    o["indent"] = T.B("indent", P).replace("direction: -z", "direction: +z")
    o["offset"] = T.A["offS10"].replace("source_pid: 1", "source_pid: %d" % P)
    o["extract_surface"] = ("  - type: extract_surface\n" + t + "    new_pid: 20\n    thickness: 0.1\n    density: 7.85e-9\n    E: 210000.0\n    nu: 0.3\n")
    o["merge"] = "  - type: merge\n    target_pids: [%d, %d]\n    pid_refs: warn\n" % (P, P + 1)
    o["loadDir"] = ("  - type: load\n    loads:\n      - part: %d\n        mode: pressure\n        value: 1.0\n        select: direction\n" % P + up % -1)
    o["loadName"] = "  - type: load\n    loads:\n      - part: p%d\n        mode: normal_pressure\n        value: 1.0\n" % P
    o["loadSet"] = ("  - type: load\n    loads:\n      - part: %d\n        mode: pressure\n        value: 1.0\n        direction: [0, 0, -1]\n"
                    "        select: set\n        set_id: 100\n" % P)
    o["boundarySet"] = "  - type: boundary\n    boundaries:\n      - part: %d\n        dof: xyz\n        select: set\n        set_id: 101\n" % P
    o["rbe3"] = T.B("rbe", P).replace("rbe2", "rbe3")
    o["contactS"] = ("  - type: contact\n    actions:\n      - action: create\n        type: tied\n        slave: { pid: 1, as_segment: true }\n"
                     "        master: { pid: %d, as_segment: true }\n" % P)
    o["control"] = "  - type: control\n    endtime: 0.1\n"
    o["cnrb2solid"] = "  - type: cnrb2solid\n"
    o["matdb"] = "  - type: matdb\n    mat_type: MAT_ELASTIC\n    materials:\n      - mid: 1\n        match: \"SUS304\"\n"
    o["restackX"] = o["restack"].replace("direction: z", "direction: x")
    for m in ("full", "czm", "mefem"):
        o["disc_" + m] = disc(m, str(P) if m == "full" else "0")
    return o


WORD = {"bendS": "bend", "warpageD": "warpage", "loadDir": "load", "loadName": "load", "rbe3": "rbe", "contactS": "contact", "contactF": "contact",
        "contactD": "contact", "restackX": "restack", "stripN": "strip", "disc_full": "disconnect full", "disc_czm": "disconnect czm",
        "disc_mefem": "disconnect mefem", "elform1": "elform", "elform13": "elform", "elform17": "elform", "elform23": "elform"}
BOTH = ("mefem", "czm")
# (덱, 방식들, 처리, 대상 PID, 두 걸음의 rc) — 두 걸음도 rc 1 인 것은 앞 산출에 할 일이 없거나(이미 나뉜 면) 지울 절점을 세트가 물고 있는 것이다
REFUSE = [("hex", BOTH, n, 2, 0) for n in ("squeeze", "bend", "warpageD", "fillet", "indent", "refine", "hex20", "elform23", "restack", "restackX",
                                          "offset", "extract_surface", "boundary", "load", "loadDir", "loadName", "rbe", "rbe3", "contactF",
                                          "contactS", "merge")]
REFUSE += [("tet", BOTH, n, 3, 0) for n in ("tet10", "elform17", "refine", "squeeze", "boundary")]
REFUSE += [("hex20", BOTH, "elform1", 2, 0), ("tet10", BOTH, "elform13", 2, 0), ("hex20", BOTH, "squeeze", 2, 0), ("shell", BOTH, "quad8", 2, 0),
           ("shell", BOTH, "elform23", 2, 0), ("shell", BOTH, "refine", 2, 0), ("shell", BOTH, "boundary", 2, 0), ("ortho", BOTH, "squeeze", 2, 0)]
REFUSE += [("hex", ("mefem",), n, 1, 0) for n in ("contactD", "disc_full", "generate", "stripN", "restackX", "merge")]
REFUSE += [("hex", ("mefem",), n, 2, 1) for n in ("replace", "disc_czm", "disc_mefem")] + [("hex", ("mefem",), "replace", 1, 1)]
SAME = [("hex", BOTH, n, 2) for n in ("split", "bendS", "warpage", "formstrain", "iga", "wrap", "contactP", "update", "matswap", "matdb", "control",
                                      "cnrb2solid", "elform2", "loadSet", "boundarySet")]
SAME += [("hex", BOTH, n, 1) for n in ("squeeze", "bend", "indent", "refine", "hex20", "elform23", "offset", "extract_surface", "boundary", "load", "rbe")]
SAME += [("hex", ("mefem",), n, 1) for n in ("hfdamp", "strip")] + [("hex", ("czm",), n, 1) for n in ("disc_full", "restack")]
SAME += [("tet", BOTH, "split", 2), ("tet10", BOTH, "elform17", 2), ("hex20", BOTH, "elform23", 2), ("hex", BOTH, "restack", 4),
         ("shell", BOTH, "elform16", 2), ("hex", BOTH, "tet10", 2), ("tet", BOTH, "hex20", 3), ("shell", BOTH, "hex20", 2)]


def parse(text):
    """_ORTHO 블록은 A · D 줄을 걷고 맨 카드로."""
    out, on = [], False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = "_ORTHO" in l
            l = l.replace("_ORTHO", "")
        elif on and "." in l and not l.startswith("$"):
            continue
        out.append(l)
    return CA.parse("\n".join(out))


def shape(text):
    """(PID 1 · 2 · 3 이 둘 이상 나눠 쓰는 절점 수, 고아 절점 수, 쪼갬 없이 한 요소만 쓰는 절점 수)."""
    xyz, elems = parse(text)
    owner, uses = {}, {}
    for _, _, pid, nodes, _ in elems:
        for n in {n for n in nodes if n > 0}:
            owner.setdefault(n, set()).add(pid)
            uses[n] = uses.get(n, 0) + 1
    return (sum(1 for s in owner.values() if len(s & {1, 2, 3}) > 1), sum(1 for n in xyz if n not in owner), sum(1 for c in uses.values() if c == 1))


def read(path):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def folder(path, deck):
    os.makedirs(path)
    write(os.path.join(path, "m.k"), deck)
    for src, name in (("tests/test_shell_flat.k", "flat.k"), ("tests/test_shell_bent.k", "bent.k"), ("examples/matswap/rubber.k", "rubber.k")):
        shutil.copy(os.path.join(REPO, src), os.path.join(path, name))
    write(os.path.join(path, "w.dat"), T.DAT)
    write(os.path.join(path, "u.dynain"), "*KEYWORD\n*NODE\n       1             0.1             0.0             0.0\n*END\n")


HEAD = "base_model: %s\noutput: %s\nmaterial:\n  E: 210000.0\n  nu: 0.3\noperations:\n"


def once(binary, d, base, out, body):
    write(os.path.join(d, out + ".yaml"), HEAD % (base, out) + body)
    return run(binary, d, "assemble", out + ".yaml")


def two(binary, d, deck, a, b):
    """안내대로 둘로 — 앞 산출(a.k)이 다음 base_model."""
    folder(d, deck)
    ra, oa = once(binary, d, "m.k", "a", a)
    if ra:
        return ra, oa, "", ""
    ry, oy = once(binary, d, "a.k", "y", b)
    return ry, oy, read(os.path.join(d, "a.k")), read(os.path.join(d, "y.k"))


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="chain_disc_")
    try:
        decks = {"hex": solids(), "tet": solids(tet=True), "ortho": solids(ortho=True), "shell": shells()}
        for name, src in (("hex20", "hex"), ("tet10", "tet")):
            d = os.path.join(root, "mk_" + name)
            folder(d, decks[src])
            rc, out = once(binary, d, "m.k", "c", "  - type: %s\n    target_pid: 0\n" % name)
            decks[name] = read(os.path.join(d, "c.k"))
            check("덱 %s 를 짓는다" % name, rc == 0 and decks[name], out[-300:])
        k = 0
        for name, modes, op, P, want in REFUSE:
            for mode in modes:
                k += 1
                d = os.path.join(root, "r%d" % k)
                folder(d, decks[name])
                old = {f: "있던 %s\n" % f for f in ("x.k", "x.dynain")}
                for f, t in old.items():
                    write(os.path.join(d, f), t)
                before = set(os.listdir(d)) | {"x.yaml"}
                body = ops(P)[op]
                rx, ox = once(binary, d, "m.k", "x", disc(mode) + body)
                lead = "%s: 같은 실행의 앞 op(disconnect %s)이 절점을 나눈 요소 " % (WORD.get(op, op), mode)
                check("R-%d ★%s %s → %s(PID %d) — rc 1 · 둘로 나누라는 글 · 새 파일 없음 · 있던 산출 그대로" % (k, name, mode, op, P),
                      rx == 1 and lead in ox and "assemble 을 둘로 나눠" in ox and set(os.listdir(d)) == before
                      and all(read(os.path.join(d, f)) == t for f, t in old.items()), (rx, ox[-400:], sorted(set(os.listdir(d)) - before)))
                ry, oy, _, ty = two(binary, os.path.join(root, "r%dy" % k), decks[name], disc(mode), body)
                ok = ry == want and "절점을 나눈 요소" not in oy and bool(ty) == (want == 0)
                if want == 0 and op not in ("merge", "generate", "stripN"):
                    ok = ok and shape(ty)[0] == 0
                check("R-%d 둘로 나누면 — rc %d%s" % (k, want, " · 나눈 면이 붙지 않은 채다" if want == 0 else ""), ok, (ry, oy[-300:], shape(ty)))
        k = 0
        for name, modes, op, P in SAME:
            for mode in modes:
                k += 1
                d = os.path.join(root, "s%d" % k)
                folder(d, decks[name])
                rx, ox = once(binary, d, "m.k", "x", disc(mode) + ops(P)[op])
                tx = read(os.path.join(d, "x.k"))
                dy = os.path.join(root, "s%dy" % k)
                ry, oy, _, ty = two(binary, dy, decks[name], disc(mode), ops(P)[op])
                same = (rx == ry == 0 and T.sig(tx) == T.sig(ty) and MV.nodes_used(tx) == MV.nodes_used(ty) and shape(tx) == shape(ty)
                        and T.cards(tx, d, "x") == T.cards(ty, dy, "y"))
                check("S-%d %s %s → %s(PID %d) — 두 걸음과 같다" % (k, name, mode, op, P), same, (rx, ox[-300:], ry, oy[-300:]))
        # 제자리 산출(output 이 base_model) — 거절이면 덱이 그대로다
        d = os.path.join(root, "inplace")
        folder(d, decks["hex"])
        rx, ox = once(binary, d, "m.k", "m", disc("mefem") + ops(2)["squeeze"])
        check("P-1 ★제자리 산출이어도 거절이면 주 덱이 그대로다", rx == 1 and read(os.path.join(d, "m.k")) == decks["hex"], (rx, ox[-300:]))
        # split 이 나눈 요소를 갈음한 뒤의 처리는 offset · restack 뒤와 같은 글(F2-2 — 더한 요소)로 멈춘다
        d = os.path.join(root, "split_after")
        folder(d, decks["hex"])
        rx, ox = once(binary, d, "m.k", "x", disc("mefem") + ops(2)["split"] + ops(2)["boundary"])
        check("P-2 disconnect → split → boundary 는 더한 요소의 글(앞 op(split))로 rc 1", rx == 1 and "앞 op(split)이 더한 요소" in ox, (rx, ox[-300:]))
        # _ORTHO 의 full 을 파트마다 — 같은 항목의 다음 파트가 나눈 연결을 읽는다(예전엔 앞 파트가 놓은 절점 16 개가 고아)
        full = "  - type: disconnect\n    mode: full\n"
        res = {}
        for tag, body in (("한 항목", full + "    target_pids: [1, 2]\n"), ("두 항목", disc("full", "1") + disc("full", "2"))):
            d = os.path.join(root, "o_" + tag)
            folder(d, decks["ortho"])
            res[tag] = once(binary, d, "m.k", "x", body) + (read(os.path.join(d, "x.k")),)
        ry, oy, _, ty = two(binary, os.path.join(root, "o_y"), decks["ortho"], disc("full", "1"), disc("full", "2"))
        for tag, (rx, ox, tx) in res.items():
            check("O ★_ORTHO full [1, 2] %s — 고아 절점 0 · 두 걸음과 같은 덱" % tag, rx == ry == 0 and shape(tx)[1] == 0 and tx == ty,
                  (rx, ox[-200:], ry, shape(tx) if tx else "", shape(ty) if ty else ""))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:600])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
