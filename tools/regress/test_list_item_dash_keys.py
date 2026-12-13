#!/usr/bin/env python3
# loads · boundaries · constraints(rbe) 목록 항목의 대시 줄(- 키: 값)에 둔 키를 하위 줄과 같게 읽는지 — 키 차례를 돌려도 산출이 같은지 보는 회귀 시험
"""목록 항목의 첫 줄 키(2026-12-13 · 10차 고침 중 새로 찾은 결함 N3).

왜 이 시험이 있나.

  assemble 의 load · boundary · rbe 항목과 단독 load · boundary · rbe 리더는 대시 줄(`- 키: 값`)에서 몇 키만 읽었다 — assemble 은 part ·
  mode · value · select(load) · part · dof · select(boundary) · part · select · type · mode(rbe), 단독 load 는 direction · curve 를 뺀 일곱.
  YAML 에서 `- direction: [0, 0, -1]⏎  part: 1` 과 `- part: 1⏎  direction: [0, 0, -1]` 은 같은 항목인데 앞 꼴의 direction 을 말없이 버려
  boundary 가 방향 영벡터로 면을 골랐다(절점 282 — 올바른 산출은 242 · rc 0). 곡선을 첫 키로 두면 곡선이 빠졌다. 이제 대시 줄 키도
  하위 줄과 같은 처리로 넘긴다(assemble 층(layers)과 같은 꼴).

무엇을 보나 — 항목마다 키 차례를 돌려(키마다 한 번씩 첫 줄로) 쓴 덱이 기준 차례(part 먼저)의 덱과 바이트 같다(rc 0 둘 다).
  A assemble load(part · mode · value · direction · select · angle · curve)
  B assemble boundary(part · dof · select · direction · angle)
  C assemble rbe(part · select · direction · angle · type · mode)
  D 단독 load · E 단독 boundary · F 단독 rbe(같은 키)
  시작 판(69b52a1f)에서 빨강 8 — direction · curve 를 첫 키로 둔 칸(angle 도 버렸지만 상자 면은 0 · 90 도라 이 덱의 산출이 같다).

usage: test_list_item_dash_keys.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
DECK = os.path.normpath(os.path.join(HERE, "..", "..", "examples", "indent", "small", "block.k"))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-300:]))
    print("  %-90s %s" % (name, "OK" if cond else "FAIL"))
    return cond


LOAD = [("part", "1"), ("mode", "pressure"), ("value", "2.5"), ("direction", "[0, 0, 1]"), ("select", "direction"), ("angle", "30.0"),
        ("curve", None)]
BND = [("part", "1"), ("dof", "xyz"), ("select", "direction"), ("direction", "[0, 0, -1]"), ("angle", "30.0")]
RBE = [("part", "1"), ("select", "direction"), ("direction", "[0, 0, -1]"), ("angle", "30.0"), ("type", "rbe3"), ("mode", "face")]


def item(keys, first, ind):
    """first 키를 대시 줄에 두고 나머지는 차례대로. ind 는 대시의 열."""
    order = [k for k in keys if k[0] == first] + [k for k in keys if k[0] != first]
    out = []
    for i, (k, v) in enumerate(order):
        lead = " " * ind + ("- " if i == 0 else "  ")
        if k == "curve":
            out.append(lead + "curve:")
            out.append(" " * (ind + 6) + "- [0.0, 0.0]")
            out.append(" " * (ind + 6) + "- [0.001, 1.0]")
        else:
            out.append(lead + "%s: %s" % (k, v))
    return "\n".join(out) + "\n"


def run(binary, d, cmd, y):
    open(os.path.join(d, "x.yaml"), "w", encoding="utf-8").write(y)
    p = subprocess.run([binary, cmd, "x.yaml"], cwd=d, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
    o = os.path.join(d, "o.k")
    data = open(o, "rb").read() if os.path.exists(o) else None
    if data is not None:
        os.remove(o)
    return p.returncode, data, p.stdout + p.stderr


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="dashkeys_")
    try:
        shutil.copy(DECK, os.path.join(root, "m.k"))
        groups = [("A assemble load", "assemble", "load", "loads", LOAD), ("B assemble boundary", "assemble", "boundary", "boundaries", BND),
                  ("C assemble rbe", "assemble", "rbe", "constraints", RBE), ("D 단독 load", "load", None, "loads", LOAD),
                  ("E 단독 boundary", "boundary", None, "boundaries", BND), ("F 단독 rbe", "rbe", None, "rbe", RBE)]
        for label, cmd, typ, lst, keys in groups:
            print("[%s]" % label)

            def yaml(first):
                # 하중은 둘째 항목을 더 둔다 — 곡선을 첫 키로 둔 항목 뒤의 「- part:」 가 곡선 점으로 먹히지 않는지(곡선 목록의 기준 열)
                second = [("part", "1"), ("mode", "pressure"), ("value", "1.0"), ("direction", "[0, 0, 1]"), ("select", "direction")]
                if cmd == "assemble":
                    y = ("base_model: m.k\noutput: o\noperations:\n  - type: %s\n    %s:\n" % (typ, lst)) + item(keys, first, 6)
                    return y + (item(second, "part", 6) if lst == "loads" else "")
                y = ("model: m.k\noutput: o\n%s:\n" % lst) + item(keys, first, 2)
                return y + (item(second, "part", 2) if lst == "loads" else "")

            rc0, ref, out0 = run(binary, root, cmd, yaml("part"))
            if not check("%s — 기준 차례(part 먼저) rc 0 · 산출" % label, rc0 == 0 and ref is not None, out0[-300:]):
                continue
            for k, _ in keys:
                if k == "part":
                    continue
                rc, data, out = run(binary, root, cmd, yaml(k))
                check("%s — %s 를 첫 줄에 — 산출이 기준과 바이트 같다" % (label, k), rc == 0 and data == ref, (rc, out[-200:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:300])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
