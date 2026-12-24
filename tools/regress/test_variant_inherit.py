#!/usr/bin/env python3
# refine · split · fillet · convert · elform 이 옵션 변형 요소의 키워드 · 덧카드를 자식 요소에 맞게 물려주는지 보는 회귀 시험(2026-12-04)
"""변형 요소 물려주기 규칙(2026-12-04 · 사용자 결정 「변형 요소 물려주기 규칙」).

왜 이 시험이 있나.

  D17(2026-12-04) 뒤 refine · convert · split · elform · fillet 의 야코비안 고침은 옵션 변형 요소(`_ORTHO` · `_DOF` · `_H20` · 변환 옵션 ·
  두께 셸 `_BETA` · COMPOSITE)가 대상에 있으면 덧카드를 물려줄 규칙이 없다며 rc 1 로 거절했다. 이제 물려줄 뜻이 정해진 것은 물려준다.
    · 쪼개는 op(refine · split · fillet) — 자식은 부모 안에 놓이므로 부모의 키워드 · 덧카드를 그대로(`_ORTHO` 의 A · D · 변환 옵션 ·
      셸 COMPOSITE 층)
    · 차수를 바꾸는 op(convert · elform) — 같은 요소: `_ORTHO` · `_DOF` 는 키워드 · 덧카드 그대로 절점 줄만 · 그 차수의 변환 옵션은 떼고
      맨 *ELEMENT_SOLID 로 · 절점 수 옵션(`_H20`)은 내림이 떼고 8 절점으로
    · 뜻이 정해지지 않은 것은 예전처럼 거절 — `_DOF` 쪼개기 · 2차 쪼개기 · 두께 셸 변형 · 이미 2차인 요소 convert(그리고 restack · merge ·
      tetremesh · meshfix — test_variant_elements F)

무엇을 보나(덱은 test_variant_elements 의 변형 덱 — 맨 상자 PID 1 + 변형 파트 902-908).
  I-1 ★refine 902(`_ORTHO`) — 자식 16 이 *ELEMENT_SOLID_ORTHO 에 · 자식마다 A · D 줄이 부모와 같다 · 자식 절점이 부모 상자 안 · info --strict
  I-2 ★refine 906(셸 COMPOSITE) — 자식 8 이 *ELEMENT_SHELL_COMPOSITE 에 · 층 줄이 부모와 같다
  I-3 ★refine 908(`_H8TOH20`) · split 902 · 908 — 자식이 부모의 키워드 블록에(ORTHO 는 A · D 줄째)
  I-4 ★fillet — 뒤집힌 `_ORTHO` 육면체를 사면체로 나누면 자식 사면체가 A · D 줄째 *ELEMENT_SOLID_ORTHO 에(예전엔 rc 1)
  I-5 ★convert hex20 — 902(`_ORTHO`) · 903(`_DOF`)은 키워드 · 덧카드 그대로 20 절점(새 중간절점은 모서리 가운데 1e-9) · 908(`_H8TOH20`)은
      옵션을 떼고 맨 *ELEMENT_SOLID 의 20 절점 카드로(그 블록에서 빠진다)
  I-6 ★convert tet10 — `_TET4TOTET10` 사면체는 옵션을 떼고 맨 *ELEMENT_SOLID 의 10 절점 카드로
  I-7 ★elform 내림 — 904(`_H20`)는 옵션을 떼고 맨 8 절점 · ELFORM 23 파트의 2차 `_ORTHO` 는 키워드 · A · D 그대로 8 절점
  I-8 거절 — refine 903(`_DOF`) · 904(`_H20`) · 905(두께 셸 `_BETA`) → rc 1 · 산출 없음(convert hex20 904 는 2026-12-23 부터 「이미 2차」 로 그대로 둔다 — test_variant_elements F-1b)
  I-9 ★셸 `_DOF`(맨 셸 갈래가 읽는다 — Card 5 의 NS1-NS4) — refine 은 NS 를 쪼갠 자식에 나눌 뜻이 없어 rc 1(예전엔 자식을 맨 *ELEMENT_SHELL
      로 써 NS 가 글 없이 사라졌다) · convert quad8 · tria6 · elform 내림은 같은 요소라 Card 5 를 그대로(예전엔 Card 5 를 버려 _DOF
      키워드에 Card 5 가 없는 덱 — rc 0) · 새 중간절점은 모서리 가운데

usage: test_variant_inherit.py <KooRemapper 바이너리>
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
EDGES = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


TV = load("test_variant_elements")


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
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


def blocks(text):
    """키워드 → [데이터 줄 묶음(블록마다)]."""
    out, kw = [], None
    for l in text.split("\n"):
        if l.startswith("*"):
            kw = l.split()[0].upper()
            out.append((kw, []))
            continue
        if out and l.strip() and not l.startswith("$"):
            out[-1][1].append(l.rstrip())
    return out


def nodes_of(text):
    nd, kw = {}, None
    for l in text.split("\n"):
        if l.startswith("*"):
            kw = l.split()[0]
            continue
        if kw == "*NODE" and l.strip() and not l.startswith("$"):
            nd[int(l[:8])] = [float(l[8 + 16 * q:24 + 16 * q]) for q in range(3)]
    return nd


def assemble(binary, d, tag, model, body):
    write(os.path.join(d, tag + ".yaml"), "base_model: %s\noutput: %s\nmaterial:\n  E: 210000.0\n  nu: 0.3\noperations:\n%s" % (model, tag, body))
    rc, out = run(binary, d, "assemble", tag + ".yaml")
    p = os.path.join(d, tag + ".k")
    return rc, out, (read(p) if rc == 0 and os.path.exists(p) else "")


def cards_in(text, kw, per):
    """그 키워드 블록들의 카드(줄 per 개씩)."""
    rows = [r for k, rs in blocks(text) if k == kw for r in rs]
    return [rows[i:i + per] for i in range(0, len(rows) - per + 1, per)], len(rows)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="vinh_")
    try:
        d = os.path.join(root, "v")
        os.makedirs(d)
        write(os.path.join(d, "box.yaml"), TV.BOX)
        run(binary, d, "generate", "box", "box.yaml")
        txt, cards = TV.with_variants(read(os.path.join(d, "box.k")))
        write(os.path.join(d, "m.k"), txt)
        src_nodes = nodes_of(txt)
        orthoAD = cards["*ELEMENT_SOLID_ORTHO"][0][2:4]

        print("[I-1 · I-2 · I-3 쪼개는 op]")
        rc, out, o = assemble(binary, d, "r902", "m.k", "  - type: refine\n    target_pid: 902\n    ratio: 2\n")
        kids, nrows = cards_in(o, "*ELEMENT_SOLID_ORTHO", 4)
        kids = [c for c in kids if int(c[0][:8]) not in (900200, 900201)]
        on = nodes_of(o)
        inside = all(all(102.999 <= on[int(c[1][k:k + 8])][0] <= 105.001 for k in range(0, 64, 8)) for c in kids) if kids else False
        check("★I-1 refine 902(_ORTHO) — rc 0 · 자식 16 이 *ELEMENT_SOLID_ORTHO 에 · A · D 줄이 부모와 같다 · 자식 절점이 부모 상자(x 103-105) 안",
              rc == 0 and len(kids) == 16 and all(c[2:4] == orthoAD for c in kids) and inside, (rc, len(kids), out[-300:]))
        if rc == 0:
            rc2, out2 = run(binary, d, "info", "r902.k", "--strict")
            m = re.search(r"Elements:\s+(\d+)", out2)
            check("I-1 info --strict — 요소 29(15 − 2 + 16) · 참조 무결성 OK", rc2 == 0 and m and int(m.group(1)) == 29, (rc2, out2[-300:]))
        comp = cards["*ELEMENT_SHELL_COMPOSITE"][0][1:]
        rc, out, o = assemble(binary, d, "r906", "m.k", "  - type: refine\n    target_pid: 906\n    ratio: 2\n")
        kids, _ = cards_in(o, "*ELEMENT_SHELL_COMPOSITE", 3)
        kids = [c for c in kids if int(c[0][:8]) not in (900600, 900601)]
        check("★I-2 refine 906(셸 COMPOSITE) — rc 0 · 자식 8 이 *ELEMENT_SHELL_COMPOSITE 에 · 층 줄 둘이 부모와 같다",
              rc == 0 and len(kids) == 8 and all(c[1:] == comp for c in kids), (rc, len(kids), out[-300:]))
        for tag, body, kw, per, n in (("r908", "  - type: refine\n    target_pid: 908\n    ratio: 2\n", "*ELEMENT_SOLID_H8TOH20", 2, 16),
                                      ("s902", "  - type: split\n    target_pid: 902\n    divisions: 2\n", "*ELEMENT_SOLID_ORTHO", 4, 4),
                                      ("s908", "  - type: split\n    target_pid: 908\n    divisions: 2\n", "*ELEMENT_SOLID_H8TOH20", 2, 4)):
            rc, out, o = assemble(binary, d, tag, "m.k", body)
            kids, _ = cards_in(o, kw, per)
            ok = rc == 0 and len(kids) == n and (per == 2 or all(c[2:4] == orthoAD for c in kids))
            check("★I-3 %s — rc 0 · 자식 %d 이 %s 에%s" % (tag, n, kw, " · A · D 줄째" if per == 4 else ""), ok, (rc, len(kids), out[-300:]))

        print("[I-4 fillet 야코비안 고침]")
        L = txt.split("\n")
        j = next(k for k, l in enumerate(L) if l.startswith("  900201"))
        nums = [L[j + 1][k:k + 8] for k in range(0, 64, 8)]
        L[j + 1] = "".join(nums[4:] + nums[:4])   # 뒤집힌 육면체
        write(os.path.join(d, "inv.k"), "\n".join(L))
        rc, out, o = assemble(binary, d, "fil", "inv.k", "  - type: fillet\n    target_pid: 902\n    radius: 0.001\n    smooth_iter: 0\n"
                                                         "    fix_jacobian: true\n")
        kids, _ = cards_in(o, "*ELEMENT_SOLID_ORTHO", 4)
        tets = [c for c in kids if int(c[0][:8]) > 900201]
        istet = all(len(set(c[1][k:k + 8] for k in range(24, 64, 8))) == 1 for c in tets)
        check("★I-4 fillet — 뒤집힌 _ORTHO 육면체의 사면체 자식이 A · D 줄째 *ELEMENT_SOLID_ORTHO 에(예전엔 rc 1)",
              rc == 0 and tets and istet and all(c[2:4] == orthoAD for c in tets), (rc, len(tets), out[-300:]))

        print("[I-5 · I-6 convert]")
        rc, out, o = assemble(binary, d, "c20", "m.k", "  - type: hex20\n    target_pid: 902\n  - type: hex20\n    target_pid: 903\n"
                                                       "  - type: hex20\n    target_pid: 908\n")
        on = nodes_of(o)
        orth, _ = cards_in(o, "*ELEMENT_SOLID_ORTHO", 5)
        dof, _ = cards_in(o, "*ELEMENT_SOLID_DOF", 4)
        dev = []
        for c in orth + dof:
            ns = [int(c[1][k:k + 8]) for k in range(0, 80, 8)] + [int(c[2][k:k + 8]) for k in range(0, 80, 8)]
            for k, (a, b) in enumerate(EDGES):
                dev.append(max(abs(on[ns[8 + k]][q] - (on[ns[a]][q] + on[ns[b]][q]) / 2) for q in range(3)))
        check("★I-5 hex20 — 902 _ORTHO 카드 둘 · 903 _DOF 카드 둘이 키워드 그대로 20 절점(두 줄) + 덧카드(A · D · NS) · 중간절점이 모서리 "
              "가운데(최대 %.1g)" % (max(dev) if dev else -1),
              rc == 0 and len(orth) == 2 and all(c[3:5] == orthoAD for c in orth) and len(dof) == 2
              and all(c[3] == cards["*ELEMENT_SOLID_DOF"][0][2] for c in dof) and dev and max(dev) < 1e-9, (rc, len(orth), len(dof), out[-300:]))
        h8, _ = cards_in(o, "*ELEMENT_SOLID_H8TOH20", 2)
        new20 = [rs for k, rs in blocks(o) if k == "*ELEMENT_SOLID_H20"]
        moved = any(any(r.startswith("  900800") for r in rs) for rs in new20)
        check("★I-5 hex20 — 908 _H8TOH20 은 변환 옵션을 떼고 *ELEMENT_SOLID_H20 의 20 절점 카드로(그 블록에서 빠졌다 · 2026-12-23)",
              rc == 0 and not h8 and moved, (rc, len(h8), out[-300:]))
        dt = os.path.join(root, "t")
        os.makedirs(dt)
        tet = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i + 1, *p) for i, p in enumerate(
            [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1)])]
        tet += ["*ELEMENT_SOLID_TET4TOTET10", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in (1, 2, 3, 4, 4, 4, 4, 4)),
                "%8d%8d" % (2, 1) + "".join("%8d" % v for v in (2, 3, 4, 5, 5, 5, 5, 5)),
                "*PART", "tets", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 16),
                "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
        write(os.path.join(dt, "t.k"), "\n".join(tet) + "\n")
        rc, out, o = assemble(binary, dt, "c10", "t.k", "  - type: tet10\n    target_pid: 1\n")
        t10 = [rs for k, rs in blocks(o) if k == "*ELEMENT_SOLID" and rs]
        ok = rc == 0 and not [rs for k, rs in blocks(o) if k == "*ELEMENT_SOLID_TET4TOTET10" and rs] and t10 \
            and len(t10[-1]) == 4 and all(len(t10[-1][q].split()) == 10 for q in (1, 3))
        check("★I-6 tet10 — _TET4TOTET10 사면체 둘이 옵션을 떼고 맨 *ELEMENT_SOLID 의 10 절점 카드로", ok, (rc, t10, out[-300:]))

        print("[I-7 elform 내림]")
        rc, out, o = assemble(binary, d, "e2", "m.k", "  - type: elform\n    target_pid: 904\n    target_elform: 2\n")
        h20 = [rs for k, rs in blocks(o) if k == "*ELEMENT_SOLID_H20" and rs]
        moved = [rs for k, rs in blocks(o) if k == "*ELEMENT_SOLID" and any(r.startswith("  900400") for r in rs)]
        ok = rc == 0 and not h20 and moved and len(moved[-1][moved[-1].index(next(r for r in moved[-1] if r.startswith("  900400"))) + 1].split()) == 8
        check("★I-7 elform 2 — 904 _H20 은 옵션을 떼고 맨 *ELEMENT_SOLID 의 8 절점 카드로", ok, (rc, h20, out[-300:]))
        # ELFORM 23 파트의 2차 _ORTHO(맨 키워드 · 20 절점)를 내린다
        L = txt.split("\n")
        o_cards = cards["*ELEMENT_SOLID_ORTHO"]
        mid0 = max(src_nodes) + 1
        extra_nodes, new_cards, nid = [], [], mid0
        for c in o_cards:
            ns = [int(c[1][k:k + 8]) for k in range(0, 64, 8)]
            allv = list(ns)
            for a, b in EDGES:
                extra_nodes.append("%8d%16.6f%16.6f%16.6f" % ((nid,) + tuple((src_nodes[ns[a]][q] + src_nodes[ns[b]][q]) / 2 for q in range(3))))
                allv.append(nid)
                nid += 1
            new_cards.append([c[0], "".join("%8d" % v for v in allv[:10]), "".join("%8d" % v for v in allv[10:]), c[2], c[3]])
        t2 = "\n".join(L)
        for c, n_ in zip(o_cards, new_cards):
            t2 = t2.replace("\n".join(c), "\n".join(n_), 1)
        k = t2.index("*ELEMENT")
        t2 = t2[:k] + "\n".join(extra_nodes) + "\n" + t2[k:]
        t2 = t2.replace("%10d%10d" % (902, 1), "%10d%10d" % (902, 23), 1)
        write(os.path.join(d, "o23.k"), t2)
        rc, out, o = assemble(binary, d, "e23", "o23.k", "  - type: elform\n    target_pid: 902\n    target_elform: 2\n")
        oc, _ = cards_in(o, "*ELEMENT_SOLID_ORTHO", 4)
        check("★I-7 elform 2 — ELFORM 23 파트의 2차 _ORTHO 는 키워드 · A · D 그대로 8 절점(넉 줄 카드)",
              rc == 0 and len(oc) == 2 and all(len(c[1].split()) == 8 and c[2:4] == orthoAD for c in oc), (rc, oc, out[-300:]))

        print("[I-8 거절 — 물려줄 뜻이 정해지지 않은 것]")
        for tag, body in (("x903", "  - type: refine\n    target_pid: 903\n    ratio: 2\n"),
                          ("x904", "  - type: refine\n    target_pid: 904\n    ratio: 2\n"),
                          ("x905", "  - type: refine\n    target_pid: 905\n    ratio: 2\n")):
            rc, out, o = assemble(binary, d, tag, "m.k", body)
            check("I-8 %s → rc 1 · 「옵션 변형 요소」 · 산출 없음" % tag, rc == 1 and "옵션 변형 요소" in out and not o, (rc, out[-300:]))
        print("[I-9 셸 _DOF — 맨 셸 갈래]")
        ds = os.path.join(root, "s")
        os.makedirs(ds)
        sh = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i + 1, *p) for i, p in enumerate(
            [(0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 1, 0), (1, 1, 0), (2, 1, 0), (0.5, 2, 0)])]
        sh += ["*NODE_SCALAR", "%8d%5d" % (901, 1), "%8d%5d" % (902, 1), "%8d%5d" % (903, 1)]
        ns_lines = ["%16s%8d%8d%8d%8d" % ("", 901, 902, 0, 0), "%16s%8d%8d%8d%8d" % ("", 0, 902, 903, 0), "%16s%8d%8d%8d%8d" % ("", 903, 0, 0, 901)]
        sh += ["*ELEMENT_SHELL_DOF",
               "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 5, 4), ns_lines[0],
               "%8d%8d%8d%8d%8d%8d" % (2, 1, 2, 3, 6, 5), ns_lines[1],
               "%8d%8d%8d%8d%8d%8d" % (3, 2, 4, 5, 7, 7), ns_lines[2],
               "*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (4, 3, 2, 3, 6, 5)]   # 맨 셸 파트(NS 없음) — 그 파트만 refine 하면 거절하지 않는다
        sh += ["*PART", "quads", "%10d%10d%10d" % (1, 1, 1), "*PART", "tris", "%10d%10d%10d" % (2, 2, 1), "*PART", "plain", "%10d%10d%10d" % (3, 1, 1),
               "*SECTION_SHELL", "%10d%10d" % (1, 16), "%10.3f%10.3f%10.3f%10.3f" % (0.1, 0.1, 0.1, 0.1),
               "*SECTION_SHELL", "%10d%10d" % (2, 16), "%10.3f%10.3f%10.3f%10.3f" % (0.1, 0.1, 0.1, 0.1),
               "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
        write(os.path.join(ds, "s.k"), "\n".join(sh) + "\n")
        sn = nodes_of(read(os.path.join(ds, "s.k")))
        rc, out, o = assemble(binary, ds, "sr", "s.k", "  - type: refine\n    target_pid: 1\n    ratio: 2\n")
        check("★I-9 refine 셸 _DOF(NS 를 쓴다) → rc 1 · 「옵션 변형 요소」 · 산출 없음(예전엔 자식을 맨 셸로 · NS 가 사라졌다 · rc 0)",
              rc == 1 and "옵션 변형 요소" in out and "_DOF" in out and not o, (rc, out[-300:]))
        rc, out, o = assemble(binary, ds, "sp", "s.k", "  - type: refine\n    target_pid: 3\n    ratio: 2\n")
        dofrows = [r for k, rs in blocks(o) if k == "*ELEMENT_SHELL_DOF" for r in rs]
        p3 = [r for k, rs in blocks(o) if k == "*ELEMENT_SHELL" for r in rs if r[8:16].strip() == "3"]
        check("I-9 refine 맨 셸 파트 3(NS 없음) → rc 0 · 자식 4(부모 EID 4 는 빠졌다) · 셸 _DOF 블록(여섯 줄)은 원문 그대로",
              rc == 0 and len(dofrows) == 6 and [r.rstrip() for r in dofrows[1::2]] == [l.rstrip() for l in ns_lines]
              and len(p3) == 4 and all(r[:8].strip() != "4" for r in p3), (rc, dofrows, p3, out[-300:]))
        rc, out, o = assemble(binary, ds, "sq", "s.k", "  - type: quad8\n    target_pid: 1\n  - type: tria6\n    target_pid: 2\n")
        rows = [r for k, rs in blocks(o) if k == "*ELEMENT_SHELL_DOF" for r in rs]
        on = nodes_of(o)
        cards2 = [rows[i:i + 2] for i in range(0, len(rows) - 1, 2)]
        dev, kept = [], len(cards2) == 3
        for c in cards2:
            ns = [int(c[0][k:k + 8]) for k in range(16, 80, 8) if c[0][k:k + 8].strip()]
            eid = int(c[0][:8])
            if eid in (1, 2):   # QUAD8 — N1-N4 코너 · N5-N8 중간절점(1-2 · 2-3 · 3-4 · 4-1)
                kept = kept and len(ns) == 8 and c[1] == ns_lines[eid - 1].rstrip()
                pairs, m0 = ((0, 1), (1, 2), (2, 3), (3, 0)), 4
            else:               # TRIA6 — Vol_I 꼴 N1 N2 N3 N3 m12 m23 m31 m31(2026-12-05 · 사용자 결정 G3 — 전엔 N1-N3 · N4-N6 중간절점 · 0 0)
                kept = kept and len(ns) == 8 and ns[3] == ns[2] and ns[7] == ns[6] and c[1] == ns_lines[2].rstrip()
                pairs, m0 = ((0, 1), (1, 2), (2, 0)), 4
            for q, (a, b) in enumerate(pairs):
                if len(ns) > m0 + q and ns[m0 + q] in on and ns[a] in on and ns[b] in on:
                    dev.append(max(abs(on[ns[m0 + q]][x] - (on[ns[a]][x] + on[ns[b]][x]) / 2) for x in range(3)))
                else:
                    dev.append(1.0)
        check("★I-9 quad8 · tria6 — 셸 _DOF 카드 셋이 키워드 그대로 Card 1(8 · 6 절점) + Card 5(NS 원문 그대로) · 중간절점이 모서리 가운데(최대 %.1g)"
              % (max(dev) if dev else -1), rc == 0 and kept and dev and max(dev) < 1e-6, (rc, rows, out[-300:]))
        if rc == 0:
            rc2, out2 = run(binary, ds, "info", "sq.k", "--strict")
            check("I-9 quad8 · tria6 되읽기 — info --strict rc 0 · 요소 4", rc2 == 0 and re.search(r"Elements:\s+4\b", out2), (rc2, out2[-300:]))
            rc, out, o = assemble(binary, ds, "sd", "sq.k", "  - type: elform\n    target_pid: 1\n    target_elform: 2\n")
            rows = [r for k, rs in blocks(o) if k == "*ELEMENT_SHELL_DOF" for r in rs]
            q4 = [r for r in rows if r[:8].strip() in ("1", "2")]
            ok = rc == 0 and len(q4) == 2 and all(len(r.split()) == 6 for r in q4) \
                and all(rows[rows.index(r) + 1] == ns_lines[int(r[:8]) - 1].rstrip() for r in q4)
            check("★I-9 elform 2(셸 내림) — quad8 _DOF 는 Card 1 을 4 절점으로 · Card 5 그대로(예전엔 Card 5 를 버렸다)", ok, (rc, rows, out[-300:]))
            if rc == 0:
                rc2, out2 = run(binary, ds, "info", "sd.k", "--strict")
                check("I-9 셸 내림 되읽기 — info --strict rc 0", rc2 == 0, (rc2, out2[-300:]))
        print("[되읽기 — info --strict]")
        for dd, k_, want in ((d, "c20", 15), (dt, "c10", 2), (d, "e2", 15), (d, "e23", 15), (d, "fil", None), (d, "r906", 21), (d, "s902", 17)):
            if not os.path.exists(os.path.join(dd, k_ + ".k")):
                check("되읽기 %s — 산출이 없다" % k_, False)
                continue
            rc, out = run(binary, dd, "info", k_ + ".k", "--strict")
            m = re.search(r"Elements:\s+(\d+)", out)
            check("되읽기 %s — info --strict rc 0 · 참조 무결성 OK%s" % (k_, "" if want is None else " · 요소 %d" % want),
                  rc == 0 and "참조 무결성 OK" in out and (want is None or (m and int(m.group(1)) == want)), (rc, m and m.group(1), out[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL — %d 항 실패 / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
