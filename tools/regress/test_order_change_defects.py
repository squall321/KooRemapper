#!/usr/bin/env python3
# convert · elform 의 차수 바꿈 기존 결함(이미 2차인 맨 카드를 다시 바꿈 · 내림이 변환 옵션을 남김)을 보는 회귀 시험(2026-12-04)
"""차수 바꿈 기존 결함(사용자 결정 2026-12-04 「열셋 모두 고친다」 7 · 9).

왜 이 시험이 있나.

  O(7) convert hex20(과 elform 23 올림)은 육면체를 HEX8 꼴로만 골라, 이미 20 절점인 맨 카드(ELFORM 23 파트의 두 줄 카드 — 리더가 코너를
       HEX8 자리에 담는다)까지 코너로 중간절점 열둘을 새로 지어 고쳐 썼다. 옛 중간절점은 고아로 남았다(rc 0 · 절점 60 가운데 고아 12).
  O(9) elform 을 1차 ELFORM(13 · 2 …)으로 내리면 변환 옵션(`_TET4TOTET10` · `_H8TOH20` — 섹션 ELFORM 이 2차여야 한다 · Vol_I Remark 1)
       키워드를 그대로 두었다(rc 0 — 옵션과 섹션이 어긋난 덱). 이제 옵션을 떼고 맨 *ELEMENT_SOLID 의 같은 절점 카드로.

무엇을 보나.
  O-1 ★hex20 — ELFORM 23 맨 두 줄 카드 파트는 그대로(절점 수 · 카드 · 섹션 그대로 · 고아 0 · 「already second-order — unchanged」)
  O-2 ★elform 23 올림 — 같다
  O-3 ★섞인 덱(20 절점 파트 1 + HEX8 파트 2) — 파트 2 만 바뀌고 새 중간절점 12 · 파트 1 의 카드 · 중간절점 그대로 · info --strict rc 0
  O-4 ★elform 13 — `_TET4TOTET10` 파트(섹션 17)의 옵션을 떼고 맨 *ELEMENT_SOLID 4 절점 카드(N4 겹침) · 섹션 13 · 절점 그대로 · strict rc 0
  O-5 ★elform 2 — `_H8TOH20` 파트(섹션 23)도 옵션을 떼고 맨 8 절점 카드 · 섹션 2
  O-6 ★내림 모드(덱에 2차 TET10 파트가 있다) — 2차 파트는 4 절점으로 · 변환 옵션 파트는 옵션을 뗀다 · strict rc 0
  O-7 대조 — 대상 밖 파트의 변환 옵션은 그대로 · 쌓은 꼴(`_ORTHO` + 변환 옵션)은 rc 1

usage: test_order_change_defects.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
PTS = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
EDGES = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def read(path):
    return open(path, encoding="utf-8", errors="replace").read()


def node_line(nid, p):
    return "%8d%16.6f%16.6f%16.6f" % (nid, p[0], p[1], p[2])


def hex20_part(base, x0):
    """x0 의 1 칸 육면체 — 코너 base+1..8 · 중간절점 base+9..20(모서리 가운데 · LS-DYNA N9-N20 차례)."""
    pts = [(x0 + p[0], p[1], p[2]) for p in PTS]
    nodes = [node_line(base + k + 1, p) for k, p in enumerate(pts)]
    for k, (a, b) in enumerate(EDGES):
        m = tuple((pts[a][j] + pts[b][j]) / 2 for j in range(3))
        nodes.append(node_line(base + 9 + k, m))
    ids = [base + k + 1 for k in range(20)]
    card = ["%8d%8d" % (1, 1), "".join("%8d" % v for v in ids[:10]), "".join("%8d" % v for v in ids[10:])]
    return nodes, card


def deck_hex20_only():
    nodes, card = hex20_part(0, 0.0)
    return "\n".join(["*KEYWORD", "*NODE"] + nodes + [
        "*PART", "quad hex", "         1         1         1",
        "*SECTION_SOLID", "         1        23",
        "*MAT_ELASTIC", "         1    7.8e-9  210000.0       0.3",
        "*ELEMENT_SOLID"] + card + ["*END", ""])


def deck_mixed():
    nodes, card = hex20_part(0, 0.0)
    nodes += [node_line(100 + k + 1, (3.0 + p[0], p[1], p[2])) for k, p in enumerate(PTS)]
    return "\n".join(["*KEYWORD", "*NODE"] + nodes + [
        "*PART", "quad hex", "         1         1         1",
        "*PART", "lin hex", "         2         2         1",
        "*SECTION_SOLID", "         1        23",
        "*SECTION_SOLID", "         2         1",
        "*MAT_ELASTIC", "         1    7.8e-9  210000.0       0.3",
        "*ELEMENT_SOLID"] + card + [
        "*ELEMENT_SOLID", "%8d%8d" % (2, 2) + "".join("%8d" % (101 + k) for k in range(8)),
        "*END", ""])


def deck_conv():
    """파트 1 — `_TET4TOTET10` 사면체(섹션 17) · 파트 2 — `_H8TOH20` 육면체(섹션 23) · 파트 3 — 맨 HEX8(섹션 1)."""
    n = [node_line(k + 1, p) for k, p in enumerate([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)])]
    n += [node_line(10 + k + 1, (3.0 + p[0], p[1], p[2])) for k, p in enumerate(PTS)]
    n += [node_line(30 + k + 1, (6.0 + p[0], p[1], p[2])) for k, p in enumerate(PTS)]
    return "\n".join(["*KEYWORD", "*NODE"] + n + [
        "*PART", "tet", "         1         1         1",
        "*PART", "hex conv", "         2         2         1",
        "*PART", "hex", "         3         3         1",
        "*SECTION_SOLID", "         1        17",
        "*SECTION_SOLID", "         2        23",
        "*SECTION_SOLID", "         3         1",
        "*MAT_ELASTIC", "         1    7.8e-9  210000.0       0.3",
        "*ELEMENT_SOLID_TET4TOTET10", "%8d%8d" % (1, 1), "%8d%8d%8d%8d%8d%8d%8d%8d" % (1, 2, 3, 4, 4, 4, 4, 4),
        "*ELEMENT_SOLID_H8TOH20", "%8d%8d" % (2, 2), "".join("%8d" % (11 + k) for k in range(8)),
        "*ELEMENT_SOLID", "%8d%8d" % (3, 3) + "".join("%8d" % (31 + k) for k in range(8)),
        "*END", ""])


def deck_conv_down():
    """O-6 — 파트 1 `_TET4TOTET10`(섹션 17) + 파트 4 맨 10 절점 사면체(섹션 16)."""
    base = deck_conv().split("\n")
    k = base.index("*PART")
    extra_nodes = [node_line(50 + j + 1, p) for j, p in enumerate([(0, 0, 3), (1, 0, 3), (0, 1, 3), (0, 0, 4),
                                                                  (0.5, 0, 3), (0.5, 0.5, 3), (0, 0.5, 3), (0, 0, 3.5), (0.5, 0, 3.5), (0, 0.5, 3.5)])]
    out = base[:k] + extra_nodes + ["*PART", "tet10", "         4         4         1", "*SECTION_SOLID", "         4        16"] + base[k:]
    e = out.index("*END")
    return "\n".join(out[:e] + ["*ELEMENT_SOLID", "%8d%8d" % (4, 4), "".join("%8d" % (51 + j) for j in range(10))] + out[e:])


def kw_blocks(text):
    out, kw = {}, None
    for l in text.split("\n"):
        if l.startswith("*"):
            kw = l.split()[0].upper()
            out.setdefault(kw, [])
            continue
        if kw and not l.startswith("$") and l.strip():
            out[kw].append(l)
    return out


def sec_elform(text, secid):
    on = False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*SECTION_SOLID"
            continue
        if on and l.strip() and not l.startswith("$") and l[:10].strip() == str(secid):
            return l[10:20].strip()
    return None


def solid_cards(text):
    """맨 *ELEMENT_SOLID 블록의 카드 — EID → 절점 목록(한 줄 꼴 · 두 줄 꼴 둘 다)."""
    out, on, cur = {}, False, None
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*ELEMENT_SOLID"
            cur = None
            continue
        if not on or not l.strip() or l.startswith("$"):
            continue
        f = [int(l[i:i + 8]) for i in range(0, len(l.rstrip()), 8)]
        if len(f) == 2:
            cur = f[0]
            out[cur] = []
        elif cur is not None and len(f) >= 3 and cur in out and len(out[cur]) < 10:
            out[cur] += f
        else:
            out[f[0]] = f[2:]
            cur = None
    return out


def nodes_of(text):
    out, on = {}, False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if on and l.strip() and not l.startswith("$"):
            out[int(l[:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
    return out


def strict(binary, d, f):
    rc, out = run(binary, d, "info", f, "--strict")
    orph = re.search(r"Orphan nodes:\s+(\d+)", out)
    return rc, (int(orph.group(1)) if orph else 0), out


def body(text):
    return [l for l in text.split("\n") if not l.startswith("$")]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="order_change_")
    try:
        write(os.path.join(d, "q.k"), deck_hex20_only())
        write(os.path.join(d, "x.k"), deck_mixed())

        print("[O-1] hex20 — 이미 20 절점인 맨 카드")
        write(os.path.join(d, "o1.yaml"), "base_model: q.k\noutput: o1\noperations:\n  - type: hex20\n")
        rc, out = run(binary, d, "assemble", "o1.yaml")
        t = read(os.path.join(d, "o1.k")) if rc == 0 else ""
        check("O-1 rc 0", rc == 0, out[-300:])
        check("O-1 ★절점 20 그대로(새 중간절점 없음)", len(nodes_of(t)) == 20, len(nodes_of(t)))
        check("O-1 ★카드 · 섹션 그대로(덱 본문이 입력과 같다)", body(t) == body(read(os.path.join(d, "q.k"))),
              [l for l in body(t) if l not in body(read(os.path.join(d, "q.k")))][:5])
        check("O-1 「already second-order — unchanged」", "already second-order" in out, out[-300:])
        rc2, orph, o2 = strict(binary, d, "o1.k")
        check("O-1 되읽기 info --strict rc 0 · 고아 0", rc2 == 0 and orph == 0, (rc2, orph, o2[-300:]))

        print("[O-2] elform 23 올림 — 같다")
        write(os.path.join(d, "o2.yaml"), "base_model: q.k\noutput: o2\noperations:\n  - type: elform\n    target_elform: 23\n")
        rc, out = run(binary, d, "assemble", "o2.yaml")
        t = read(os.path.join(d, "o2.k")) if rc == 0 else ""
        check("O-2 ★rc 0 · 절점 20 그대로 · 고아 0", rc == 0 and len(nodes_of(t)) == 20 and strict(binary, d, "o2.k")[1] == 0,
              (rc, len(nodes_of(t)), out[-300:]))

        print("[O-3] 섞인 덱 — HEX8 파트만 바뀐다")
        write(os.path.join(d, "o3.yaml"), "base_model: x.k\noutput: o3\noperations:\n  - type: hex20\n")
        rc, out = run(binary, d, "assemble", "o3.yaml")
        t = read(os.path.join(d, "o3.k")) if rc == 0 else ""
        nn = nodes_of(t)
        check("O-3 rc 0 · 「converted 1 elements, added 12 mid-edge nodes」", rc == 0 and "converted 1 elements, added 12 mid-edge nodes" in out,
              out[-300:])
        check("O-3 ★절점 28 + 12 = 40", len(nn) == 40, len(nn))
        check("O-3 ★파트 1 카드(중간절점 9-20) 그대로", all(("".join("%8d" % v for v in r)) in t for r in (range(1, 11), range(11, 21))),
              [l for l in t.split("\n") if l.startswith("       1")][:4])
        rc2, orph, o2 = strict(binary, d, "o3.k")
        check("O-3 ★되읽기 info --strict rc 0 · 고아 0", rc2 == 0 and orph == 0, (rc2, orph, o2[-300:]))

        write(os.path.join(d, "c.k"), deck_conv())
        write(os.path.join(d, "cd.k"), deck_conv_down())
        print("[O-4] elform 13 — `_TET4TOTET10` 옵션을 뗀다")
        write(os.path.join(d, "o4.yaml"), "base_model: c.k\noutput: o4\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 13\n")
        rc, out = run(binary, d, "assemble", "o4.yaml")
        t = read(os.path.join(d, "o4.k")) if rc == 0 else ""
        kb = kw_blocks(t)
        check("O-4 rc 0", rc == 0, out[-300:])
        check("O-4 ★*ELEMENT_SOLID_TET4TOTET10 블록에 카드가 없다(요소 1 이 빠졌다)", not kb.get("*ELEMENT_SOLID_TET4TOTET10"), kb.get("*ELEMENT_SOLID_TET4TOTET10"))
        sc = solid_cards(t)
        check("O-4 ★요소 1 이 맨 *ELEMENT_SOLID 의 4 절점 카드(N4 겹침)", sc.get(1) == [1, 2, 3, 4, 4, 4, 4, 4], sc.get(1))
        check("O-4 ★섹션 1 ELFORM 13 · 절점 그대로 20(새 절점 없음)", sec_elform(t, 1) == "13" and len(nodes_of(t)) == 20,
              (sec_elform(t, 1), len(nodes_of(t))))
        check("O-4 대상 밖 파트 2 의 *ELEMENT_SOLID_H8TOH20 그대로", len(kb.get("*ELEMENT_SOLID_H8TOH20", [])) == 2 and sec_elform(t, 2) == "23", list(kb)[:12])
        rc2, orph, o2 = strict(binary, d, "o4.k")
        check("O-4 ★되읽기 info --strict rc 0", rc2 == 0, o2[-300:])

        print("[O-5] elform 2 — `_H8TOH20` 옵션을 뗀다")
        write(os.path.join(d, "o5.yaml"), "base_model: c.k\noutput: o5\noperations:\n  - type: elform\n    target_pid: 2\n    target_elform: 2\n")
        rc, out = run(binary, d, "assemble", "o5.yaml")
        t = read(os.path.join(d, "o5.k")) if rc == 0 else ""
        kb, sc = kw_blocks(t), solid_cards(t)
        check("O-5 ★rc 0 · *ELEMENT_SOLID_H8TOH20 블록이 비었다 · 요소 2 가 맨 8 절점 카드 · 섹션 2 ELFORM 2",
              rc == 0 and not kb.get("*ELEMENT_SOLID_H8TOH20") and sc.get(2) == list(range(11, 19)) and sec_elform(t, 2) == "2",
              (rc, list(kb)[:12], sc.get(2), sec_elform(t, 2), out[-200:]))
        check("O-5 되읽기 info --strict rc 0", strict(binary, d, "o5.k")[0] == 0)

        print("[O-6] 내림 모드 — 2차 TET10 파트 + 변환 옵션 파트")
        write(os.path.join(d, "o6.yaml"), "base_model: cd.k\noutput: o6\noperations:\n  - type: elform\n    target_pids: [1, 4]\n    target_elform: 13\n")
        rc, out = run(binary, d, "assemble", "o6.yaml")
        t = read(os.path.join(d, "o6.k")) if rc == 0 else ""
        kb, sc = kw_blocks(t), solid_cards(t)
        check("O-6 ★rc 0 · 옵션 블록이 비었다 · 요소 1 맨 4 절점 · 요소 4 는 4 절점으로 내림 · 섹션 1 · 4 ELFORM 13",
              rc == 0 and not kb.get("*ELEMENT_SOLID_TET4TOTET10") and sc.get(1) == [1, 2, 3, 4, 4, 4, 4, 4] and
              sc.get(4, [])[:4] == [51, 52, 53, 54] and sec_elform(t, 1) == "13" and sec_elform(t, 4) == "13",
              (rc, list(kb)[:12], sc.get(1), sc.get(4), sec_elform(t, 1), sec_elform(t, 4), out[-200:]))
        check("O-6 되읽기 info --strict rc 0", strict(binary, d, "o6.k")[0] == 0)

        print("[O-7] 쌓은 꼴 — 거절")
        write(os.path.join(d, "s.k"), deck_conv().replace("*ELEMENT_SOLID_TET4TOTET10\n", "*ELEMENT_SOLID_ORTHO_TET4TOTET10\n").replace(
            "%8d%8d%8d%8d%8d%8d%8d%8d\n" % (1, 2, 3, 4, 4, 4, 4, 4),
            "%8d%8d%8d%8d%8d%8d%8d%8d\n%16.6f%16.6f%16.6f\n%16.6f%16.6f%16.6f\n" % (1, 2, 3, 4, 4, 4, 4, 4, 1, 0, 0, 0, 1, 0)))
        write(os.path.join(d, "o7.yaml"), "base_model: s.k\noutput: o7\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 13\n")
        rc, out = run(binary, d, "assemble", "o7.yaml")
        check("O-7 쌓은 꼴(_ORTHO_TET4TOTET10)은 rc 1 · 「쌓은 꼴」 · 산출 없음",
              rc == 1 and "쌓은 꼴" in out and not os.path.exists(os.path.join(d, "o7.k")), (rc, out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:400])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
