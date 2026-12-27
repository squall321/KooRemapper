#!/usr/bin/env python3
# 옛 차례로 적힌 10 절점 사면체가 든 덱을 받은 단독 명령이 빠짐없이 경고 한 줄을 말하는지 도움말 사례 전수로 보는 회귀 시험
"""옛 차례 10 절점 사면체의 경고 — 단독 명령 전수 (2026-12-22).

왜 이 시험이 있나.

  사용자 결정(12-22) 「중간절점을 고르는 기능은 파일을 쓰지 않고 까닭을 말한다 … 그 밖에는 경고 한 줄.」 을 처음 지은 판은 info · modelmeta ·
  assemble 계열만 말했다. 덱을 글로 고치는 contact · relax · optimize · cleanup-nodes · extract-parts 를 비롯해 제 길로 덱을 읽는 단독 명령
  서른둘과 matswap 의 위치 인자 꼴 · stackwrap 의 shift: false 꼴은 아무 말 없이 옛 차례 덱을 그대로 실어 보냈다.

무엇을 보나.

  A 전수 — 도움말의 모든 명령(ops_help.OPS)을 사례 그대로 돌리되 입력 덱마다 작은 10 절점 사면체 파트를 하나 더 넣는다. 옛 차례면 덱 하나에
    한 줄([WARN] · 수 · 첫 EID), 매뉴얼 차례면 0 줄, 종료 코드와 생긴 파일 이름은 두 차례가 같다. 말하지 않는 명령은 까닭과 함께 SILENT 에
    적는다 — 새 명령이 표에 없으면 빨갛다
  B 도움말 사례가 덱을 안 읽는 꼴 · 다른 길 — matdb(적용) · matswap 위치 인자 · 접촉 analyze · relax strip
  C 덱을 글로 고치는 명령 — 요소가 · 섹션째 인클루드에 · LONG=Y · I10=Y · 콤마 섹션 · _TITLE 섹션 · ELFORM 17 · 메시를 못 읽는 덱은 말없이 제 일을 한다

usage: test_tet10_order_warning.py <KooRemapper 바이너리>
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "help"))
from ops_help import OPS  # noqa: E402

FAILS, OKS = [], []
MARK = "10 절점 사면체 1 개(첫 EID 990001)의 중간절점이 매뉴얼 차례"
C = [(0, 0, 0), (4, 0, 0), (0, 4, 0), (0, 0, 4)]
MANUAL = [(0, 1), (1, 2), (0, 2), (1, 3), (2, 3), (0, 3)]   # Vol_I 그림 19-31
OLD = MANUAL[:3] + [(0, 3), (1, 3), (2, 3)]                 # 2026-12-22 앞 판이 쓴 차례

# 말하지 않는 명령과 까닭
SILENT = {
    "map": "10 절점 사면체가 든 덱을 받지 않는다(rc 1 · 산출 없음)",
    "unfold": "10 절점 사면체가 든 덱을 받지 않는다(rc 1 · 산출 없음)",
    "generate": "덱을 읽지 않는다", "generate-var": "기준 덱의 상자 크기만 잰다 — 요소를 보지도 싣지도 않는다",
    "battery": "덱을 읽지 않는다", "foldsurface": "덱을 읽지 않는다", "refshell": "덱을 읽지 않는다", "relaxjudge": "덱을 읽지 않는다", "version": "덱을 읽지 않는다",
}
TWO = {"strain", "prestress", "linkage-fit", "rebind_entities_after_remesh"}   # 덱을 둘 읽는다 — 덱마다 한 줄
REFUSE = {"disconnect"}   # 중간절점을 고르는 사례(mefem) — 옛 차례면 rc 1 이고 까닭을 말한다
GMSH = {"tetremesh", "meshfix"}


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"), flush=True)
    return cond


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f: f.write(text)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f: return f.read()


def run(binary, d, args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def said(out): return [l for l in out.split("\n") if MARK in l]


def coords(lines):
    on, out, w = False, [], width(lines)
    for l in lines:
        if l[:1] == "*": on = l.upper().split()[0].rstrip("%+-") == "*NODE"; continue
        if not on or l[:1] == "$" or not l.strip(): continue
        t = l.split(",") if "," in l else [l[:w]] + [l[w + max(w, 16) * q:w + max(w, 16) * (q + 1)] for q in range(3)]
        try: out.append([float(x) for x in t[1:4]])
        except ValueError: out.append([float(x) for x in l.split()[1:4]])
    return out


def width(lines):
    key = next((l.upper() for l in lines if l.upper().startswith("*KEYWORD")), "")
    return 20 if "LONG=Y" in key else 10 if "I10=Y" in key else 8


def tet(order, at=(0.0, 0.0, 0.0), h=1.0, elform=16, w=8):
    """10 절점 사면체 하나 — (절점 줄, 나머지 카드) · 요소 · 절점 줄은 그 덱의 폭으로, 나머지는 콤마"""
    p = C + [tuple((C[a][k] + C[b][k]) / 2 for k in range(3)) for a, b in order]
    return (["*NODE"] + [str(990001 + i).rjust(w) + "".join(("%.6f" % (at[k] + h * q[k])).rjust(max(w, 16)) for k in range(3)) for i, q in enumerate(p)],
            ["*PART", "t10", "9991,9991,9991", "*SECTION_SOLID", "9991,%d" % elform, "*MAT_ELASTIC", "9991,7.85e-9,210000.0,0.3",
             "*ELEMENT_SOLID", "990001".rjust(w) + "9991".rjust(w), "".join(str(990001 + i).rjust(w) for i in range(10))])


def inject(path, order):
    """덱의 상자 위에 작은 10 절점 사면체 파트를 더한다(절점이 없는 파일은 그대로) → {옛 지문: 새 지문}"""
    lines = read(path).split("\n")
    P = coords(lines)
    if not P: return {}
    lo, hi = [min(p[k] for p in P) for k in range(3)], [max(p[k] for p in P) for k in range(3)]
    h = max(min([b - a for a, b in zip(lo, hi) if b > a] or [1.0]) / 40, 1e-3)
    nodes, cards = tet(order, [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, hi[2] + h], h, w=width(lines))
    at = next((i for i, l in enumerate(lines) if l.upper().startswith("*END")), len(lines))
    old = hashlib.sha256(open(path, "rb").read()).hexdigest()
    lines[at:at] = nodes + cards
    write(path, "\n".join(lines))
    return {old: hashlib.sha256(open(path, "rb").read()).hexdigest()}


def tree(d): return sorted(os.path.relpath(os.path.join(p, f), d) for p, _, fs in os.walk(d) for f in fs)


def all_ops(binary, root):
    print("A 도움말의 모든 명령")
    gmsh = os.path.isfile(os.environ.get("KOOREMAPPER_GMSH", "")) or shutil.which("gmsh")
    noshift = next(o for o in OPS if o["name"] == "stackwrap")   # 옮기지 않는 꼴은 조립기를 거치지 않는다
    noshift = dict(noshift, files={k: v + ("\nshift: false\n" if k.endswith(".yaml") else "") for k, v in noshift["files"].items()}, tag="stackwrap shift: false")
    for o in OPS + [noshift]:
        op = o["name"]
        if op in GMSH and not gmsh:
            print("  (gmsh 없음 — %s 는 건너뛴다)" % op); continue
        t = os.path.join(root, op)
        os.makedirs(t)
        for need in o["needs"]: shutil.copytree(os.path.dirname(os.path.join(REPO, need)), os.path.join(t, os.path.dirname(need)), dirs_exist_ok=True)
        for name, text in o["files"].items(): write(os.path.join(t, name), text)
        for c in o["cmds"][:-1]:
            rc, out = run(binary, t, c.split()[1:])
            if rc: raise RuntimeError("준비 명령 실패 %s: %s" % (c, out[-300:]))
        got = {}
        for tag, order in (("옛", OLD), ("새", MANUAL)):
            d = t + "_" + tag
            shutil.copytree(t, d)
            sums = {}
            for f in tree(d):
                if f.endswith((".k", ".key", ".inc")): sums.update(inject(os.path.join(d, f), order))
            for f in tree(d):   # 덱의 지문을 적은 파일(기저 머리 · 계획)은 고친 덱의 지문으로
                if f.endswith((".json", ".yaml")):
                    text = read(os.path.join(d, f))
                    for a, b in sums.items(): text = text.replace(a, b)
                    write(os.path.join(d, f), text)
            rc, out = run(binary, d, o["cmds"][-1].split()[1:])
            got[tag] = (rc, said(out), tree(d), out)
        a, b = got["옛"], got["새"]
        op_name = o.get("tag", op)
        same = a[2] == b[2] or (op == "deck_variants" and len(a[2]) == len(b[2]))   # deck_variants 의 이름은 덱의 지문에서 나온다
        info = "rc %d/%d 줄 %d/%d\n%s" % (a[0], b[0], len(a[1]), len(b[1]), a[3][-300:])
        if op in SILENT: check("A %s — 말하지 않는다(%s)" % (op, SILENT[op]), not a[1] and not b[1] and (op not in ("map", "unfold") or a[0] == b[0] == 1), info)
        elif op in REFUSE: check("A ★%s — 옛 차례면 덱을 읽을 때 말하고 멈춘다" % op, a[0] == 1 and len(a[1]) == 1 and b[0] == 0 and not b[1], info)
        else: check("A ★%s — 옛 차례면 %s · 매뉴얼 차례면 말없음 · rc 와 생긴 파일은 같다" % (op_name, "덱마다 한 줄(둘)" if op in TWO else "한 줄"),
                    len(a[1]) == (2 if op in TWO else 1) and all("[WARN]" in l for l in a[1]) and not b[1] and a[0] == b[0] and same, info)
        shutil.rmtree(t); shutil.rmtree(t + "_옛"); shutil.rmtree(t + "_새")


HEX = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]


def deck(order, w=10, elform=16, section=None, include=None, whole=False):
    """육면체 하나(파트 1)와 10 절점 사면체 하나(파트 9991). include 면 사면체의 절점 · 요소는(whole 이면 그 파트 · 섹션도) 그 파일에"""
    c = lambda *v: "".join(str(x).rjust(w) for x in v)
    key = "*KEYWORD LONG=Y" if w == 20 else "*KEYWORD I10=Y"
    nodes, cards = tet(order, (3.0, 0.0, 0.0), 0.25, elform, w)
    if section: cards[3:5] = section
    head = [key, "*PART", "box", c(1, 1, 1), "*SECTION_SOLID", c(1, 1), "*MAT_ELASTIC", c(1, "7.85e-9", "210000.0", "0.3")]
    head += ["*NODE"] + [c(k + 1) + "".join(("%.6f" % x).rjust(max(w, 16)) for x in p) for k, p in enumerate(HEX)] + ["*ELEMENT_SOLID", c(1, 1, *range(1, 9))]
    head += ["*CONTACT_AUTOMATIC_SINGLE_SURFACE", c(0), c(0.1), c(1.0)]
    mesh, own = nodes + cards[-3:], cards[:-3]
    if whole: mesh, own = own + mesh, []
    text = "\n".join(head + own + (["*INCLUDE", include] if include else mesh) + ["*END", ""])
    return text, "\n".join([key] + mesh + ["*END", ""])


TEXT = {   # 덱을 글로 고치는(메시를 들지 않는) 명령 → 설정
    "relax": "model: m.k\noutput: o.k\nlevel: 1\n",
    "optimize": "model: m.k\noutput: o.k\noptimize: rubber\npids: [1]\n",
    "contact": "model: m.k\noutput: o.k\ncontacts:\n  - action: create\n    type: automatic_single_surface\n    slave: { pid: 1 }\n",
    "implicit": "model: m.k\noutput: o.k\nendtime: 1.0\n",
    "explicit": "model: m.k\noutput: o.k\n",
    "modal": "model: m.k\noutput: o.k\nnum_modes: 5\n",
    "stabilize": "model: m.k\noutput: o.k\nmode: explicit\nlevel: 1\n",
    "database": "model: m.k\noutput: o.k\npreset: drop\ndt: 0.0001\n",
    "cleanup-nodes": "model: m.k\noutput: o.k\nmode: safe\n",
    "extract-parts": "model: m.k\noutput: o.k\nparts: [1]\n",
    "strip": "model: m.k\noutput: o.k\nkeywords: [\"*CONTACT_AUTOMATIC_SINGLE_SURFACE\"]\n",
}


def more(binary, root):
    print("B 다른 길")
    d = os.path.join(root, "b")
    os.makedirs(d)
    text = {"옛": deck(OLD)[0], "새": deck(MANUAL)[0]}
    write(os.path.join(d, "bundle.k"), "*KEYWORD\n*PART\nrubber\n%10d%10d%10d\n*MAT_ELASTIC\n%10d%10s%10s%10s\n*END\n" % (1, 0, 5, 5, "1.0e-9", "10.0", "0.45"))
    cases = [("matswap 위치 인자", ["matswap", "m.k", "bundle.k", "1", "o.k"], None),
             ("contact analyze", ["contact", "a.yaml"], "model: m.k\ncontacts:\n  - action: analyze\n"),
             ("relax strip", ["relax", "a.yaml"], "model: m.k\noutput: o.k\nstrip: true\n"),
             ("matdb", ["matdb", "a.yaml"], "model: m.k\noutput: o\nmat_type: MAT_ELASTIC\nmaterials:\n  - mid: 1\n    match: \"SUS304\"\n")]
    for name, args, y in cases:
        got = {}
        for tag in text:
            write(os.path.join(d, "m.k"), text[tag])
            if y: write(os.path.join(d, "a.yaml"), y)
            got[tag] = run(binary, d, args)
        check("B ★%s — 옛 차례면 한 줄 · 매뉴얼 차례면 말없음 · rc 0" % name, got["옛"][0] == got["새"][0] == 0 and len(said(got["옛"][1])) == 1 and not said(got["새"][1]),
              "rc %d/%d\n%s" % (got["옛"][0], got["새"][0], got["옛"][1][-500:]))
    print("C 덱을 글로 고치는 명령 — 덱의 꼴")
    forms = [("맨 덱", {}), ("요소가 인클루드에", {"include": "t10.inc"}), ("파트 · 섹션째 인클루드에", {"include": "t10.inc", "whole": True}), ("LONG=Y · 20 칸 섹션", {"w": 20, "section": ["*SECTION_SOLID", "%20d%20d" % (9991, 16)]}), ("ELFORM 17 · _TITLE 섹션", {"section": ["*SECTION_SOLID_TITLE", "t10 sec", "%10d%10d" % (9991, 17)]})]
    for op, y in TEXT.items():
        write(os.path.join(d, "a.yaml"), y)
        for name, kw in forms:
            got = {}
            for tag, order in (("옛", OLD), ("새", MANUAL)):
                t, inc = deck(order, **kw)
                write(os.path.join(d, "m.k"), t); write(os.path.join(d, "t10.inc"), inc)
                rc, out = run(binary, d, [op, "a.yaml"])
                got[tag] = (rc, said(out), out)
            check("C ★%s · %s — 옛 차례면 한 줄 · 매뉴얼 차례면 말없음 · rc 는 같다" % (op, name), len(got["옛"][1]) == 1 and not got["새"][1] and got["옛"][0] == got["새"][0],
                  "rc %d/%d 줄 %d/%d\n%s" % (got["옛"][0], got["새"][0], len(got["옛"][1]), len(got["새"][1]), got["옛"][2][-500:]))
    # 메시 읽기가 못 읽는 덱(정수 상한을 넘는 절점 번호) — 글만 고치는 명령은 예전처럼 끝난다
    write(os.path.join(d, "m.k"), deck(OLD)[0].replace("*END", "*NODE\n3000000001,0.0,0.0,0.0\n*END"))
    write(os.path.join(d, "a.yaml"), TEXT["relax"])
    rc, out = run(binary, d, ["relax", "a.yaml"])
    check("C 메시를 못 읽는 덱 — relax 는 예전처럼 rc 0", rc == 0 and not said(out), out[-400:])


def main():
    if len(sys.argv) < 2:
        print(__doc__); return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="t10warn_")
    try:
        all_ops(binary, root); more(binary, root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("\n%d OK · %d FAIL" % (len(OKS), len(FAILS)))
    for f in FAILS: print("FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
