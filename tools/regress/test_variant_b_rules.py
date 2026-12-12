#!/usr/bin/env python3
# δ6a 설계 「권고대로 모두」 의 물려주기 짓기(셸 COMPOSITE 차수 바꿈 · fillet 변환 옵션 · restack · merge · meshfix)를 보는 회귀 시험(2026-12-04)
"""변형 요소 물려주기 — δ6a 설계 「권고대로 모두」(사용자 결정 2026-12-04).

왜 이 시험이 있나.

  δ6a 물려주기 규칙은 뜻이 정해지지 않은 것을 rc 1 로 두었다. 사용자가 δ6a 설계 권고를 모두 받았다.
    B-1 셸 COMPOSITE 의 차수 바꿈(convert quad8 · tria6 · elform 올림 · 내림)은 같은 요소 — 층 카드(MID · THICK · B) 그대로 Card 1 의 절점만
    B-2 fillet 의 야코비안 고침이 변환 옵션 육면체(`_H8TOH20` …)를 사면체로 나누면 자식은 `_TET4TOTET10`(예전엔 rc 1)
    B-3 restack · merge(assemble · 단독) · meshfix — 새 요소가 한 부모 안에 놓이지 않는 op 은 부모가 모두 같은 키워드 · 덧카드일 때만 물려준다
        (예전엔 변형이 있으면 늘 rc 1). 섞였거나 덧카드가 갈리면 rc 1 그대로. ORTHO 의 D 가 영벡터(A1 = BETA 각 — 요소 틀 기준)여도 키워드 ·
        덧카드 원문을 그대로 물려준다(2026-12-05 · 사용자 결정 「둘 다 물려준다」 — tetremesh 와 같다 · 그 전엔 그 꼴만 rc 1)

무엇을 보나.
  B-1 ★quad8 — COMPOSITE 셸 둘(층 둘 · 셋)이 8 절점 Card 1(새 중간절점은 모서리 가운데 1e-9) · 층 줄 원문 그대로 · info --strict rc 0
      · elform 2 로 내리면 4 절점 · 층 줄 그대로 · tria6 — 삼각형 COMPOSITE 도 층 줄 그대로
  B-2 ★fillet — 뒤집힌 `_H8TOH20` 육면체의 사면체 자식이 *ELEMENT_SOLID_TET4TOTET10 에(4 절점 · N4 겹침 · 부피 양) · 새 파트 PID 2(2026-12-05) · 부모 카드 없음
  B-3 ★restack — 같은 ORTHO 방향의 두 층 파트를 두 층으로 → 새 요소가 *ELEMENT_SOLID_ORTHO 에 A · D 째 · 옛 카드 · 덧줄 없음 · strict rc 0
      · 덧카드가 갈린다 → rc 1 · ★D = 0(A1 = 1 · A1 = 0 둘) → 물려준다 · A · D 원문 그대로 · strict rc 0 · 알림 없음(tetremesh 처럼)
      · ★assemble merge · 단독 merge — 같은 방향 두 파트를 합친 요소가 ORTHO 블록에 A · D 째(D = 0 도)
      · ★meshfix — 모두 같은 방향의 ORTHO 사면체 파트를 다시 짜면 새 사면체가 ORTHO 블록에 A · D 째(옛 덧줄 없음 · D = 0 도)
      · ★tetremesh — D = 0 의 ORTHO 사면체 덱을 다시 나누면 남은 · 새 사면체 모두 ORTHO 블록에 A · D 그대로(넷이 같은 규칙 · 같은 무알림)

usage: test_variant_b_rules.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=900, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def read(path):
    return open(path, encoding="utf-8", errors="replace").read()


def node_line(nid, p):
    return "%8d%16.6f%16.6f%16.6f" % (nid, p[0], p[1], p[2])


def nodes_of(text):
    out, on = {}, False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if on and l.strip() and not l.startswith("$"):
            out[int(l[:8])] = tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3))
    return out


def block(text, kw):
    rows, cur = [], None
    for l in text.split("\n"):
        if l.startswith("*"):
            cur = l.split()[0].upper()
            continue
        if cur == kw and l.strip() and not l.startswith("$"):
            rows.append(l.rstrip())
    return rows


PLY1 = "%10d%10.2f%10.2f%10s%10d%10.2f%10.2f" % (1, 0.25, 0.0, "", 1, 0.25, 90.0)
PLY2 = "%10d%10.2f%10.2f" % (1, 0.1, 45.0)


def deck_composite():
    pts = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0), (4, 0, 0), (4, 2, 0), (6, 0, 0)]
    return "\n".join(["*KEYWORD", "*NODE"] + [node_line(k + 1, p) for k, p in enumerate(pts)] + [
        "*PART", "comp", "%10d%10d%10d" % (1, 1, 1), "*PART", "tri", "%10d%10d%10d" % (2, 2, 1),
        "*SECTION_SHELL", "%10d%10d%10.1f%10d" % (1, 16, 1.0, 2), "%10.1f%10.1f%10.1f%10.1f" % (0.5, 0.5, 0.5, 0.5),
        "*SECTION_SHELL", "%10d%10d%10.1f%10d" % (2, 16, 1.0, 2), "%10.1f%10.1f%10.1f%10.1f" % (0.5, 0.5, 0.5, 0.5),
        "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
        "*ELEMENT_SHELL_COMPOSITE",
        "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4), PLY1,
        "%8d%8d%8d%8d%8d%8d" % (2, 1, 2, 5, 6, 3), PLY1, PLY2,
        "%8d%8d%8d%8d%8d%8d" % (3, 2, 5, 7, 6, 6), PLY2,
        "*END", ""])


def comp_cards(rows):
    """COMPOSITE 블록 — Card 1(EID 와 절점) 뒤 층 줄들. 층 줄은 넷째 칸(10 칸 표)이 비었다."""
    out, cur = {}, None
    for r in rows:
        if r[30:40].strip() == "" and len(r) > 30 or (len(r) <= 30 and "." in r):
            if cur is not None:
                out[cur][1].append(r)
            continue
        f = [int(r[k:k + 8]) for k in range(0, len(r), 8)]
        cur = f[0]
        out[cur] = (f[2:], [])
    return out


def deck_h8toh20_inverted():
    pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    inv = (5, 6, 7, 8, 1, 2, 3, 4)   # 위아래를 바꾼 뒤집힌 육면체
    return "\n".join(["*KEYWORD", "*NODE"] + [node_line(k + 1, p) for k, p in enumerate(pts)] + [
        "*PART", "conv", "%10d%10d%10d" % (1, 1, 1),
        "*SECTION_SOLID", "%10d%10d" % (1, 23),
        "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
        "*ELEMENT_SOLID_H8TOH20", "%8d%8d" % (1, 1), "".join("%8d" % v for v in inv),
        "*END", ""])


def tet_volume(xyz, ns):
    a, b, c, d = (xyz[n] for n in ns[:4])
    u = [b[k] - a[k] for k in range(3)]
    v = [c[k] - a[k] for k in range(3)]
    w = [d[k] - a[k] for k in range(3)]
    return (u[0] * (v[1] * w[2] - v[2] * w[1]) - u[1] * (v[0] * w[2] - v[2] * w[0]) + u[2] * (v[0] * w[1] - v[1] * w[0])) / 6.0


A_LINE = "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0)
D_LINE = "%16.6f%16.6f%16.6f" % (0.0, 1.0, 0.0)
MATCARD = ("    material_card: |\n      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n"
           "           @MID@  7.85E-09  2.10E+05       0.3\n")


def deck_ortho_stack(d_lines=None, a_lines=None):
    """파트 1 · 2 — 2 x 1 x 1 의 육면체 둘이 z 로 쌓였다(파트 1 아래 · 2 위) · 모두 *ELEMENT_SOLID_ORTHO(A · D 줄 — a_lines · d_lines 로 바꾼다)."""
    pts = [(x, y, z) for z in (0.0, 0.5, 1.0) for y in (0, 1) for x in (0, 1, 2)]
    nid = {p: k + 1 for k, p in enumerate(pts)}
    def hexn(x0, z0, z1):
        return [nid[(x0, 0, z0)], nid[(x0 + 1, 0, z0)], nid[(x0 + 1, 1, z0)], nid[(x0, 1, z0)],
                nid[(x0, 0, z1)], nid[(x0 + 1, 0, z1)], nid[(x0 + 1, 1, z1)], nid[(x0, 1, z1)]]
    cards, e = [], 0
    for pid, (z0, z1) in ((1, (0.0, 0.5)), (2, (0.5, 1.0))):
        for x0 in (0, 1):
            e += 1
            dl = (d_lines or {}).get(e, D_LINE)
            al = (a_lines or {}).get(e, A_LINE)
            cards += ["%8d%8d" % (e, pid), "".join("%8d" % v for v in hexn(x0, z0, z1)), al, dl]
    return "\n".join(["*KEYWORD", "*NODE"] + [node_line(nid[p], p) for p in pts] + [
        "*PART", "lower", "%10d%10d%10d" % (1, 1, 1), "*PART", "upper", "%10d%10d%10d" % (2, 2, 1),
        "*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SOLID", "%10d%10d" % (2, 1),
        "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
        "*ELEMENT_SOLID_ORTHO"] + cards + ["*END", ""])


def ortho_cards(text):
    rows = block(text, "*ELEMENT_SOLID_ORTHO")
    return [rows[i:i + 4] for i in range(0, len(rows), 4)]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="variant_b_")
    try:
        write(os.path.join(d, "c.k"), deck_composite())
        print("[B-1] 셸 COMPOSITE 차수 바꿈")
        write(os.path.join(d, "q.yaml"), "base_model: c.k\noutput: q\noperations:\n  - type: quad8\n    target_pid: 1\n  - type: tria6\n    target_pid: 2\n")
        rc, out = run(binary, d, "assemble", "q.yaml")
        t = read(os.path.join(d, "q.k")) if rc == 0 else ""
        nn, cc = nodes_of(t), comp_cards(block(t, "*ELEMENT_SHELL_COMPOSITE"))
        check("B-1 rc 0(예전엔 「셸 COMPOSITE 의 차수를 바꿀 뜻이 정해지지 않았다」 rc 1)", rc == 0, out[-300:])
        mid_ok = True
        for eid in (1, 2):
            ns = cc.get(eid, ([], []))[0]
            if len(ns) != 8:
                mid_ok = False
                continue
            for k, (a, b) in enumerate(((0, 1), (1, 2), (2, 3), (3, 0))):
                m = nn[ns[4 + k]]
                mid_ok = mid_ok and all(abs(m[q] - (nn[ns[a]][q] + nn[ns[b]][q]) / 2) < 1e-9 for q in range(3))
        check("B-1 ★사각형 COMPOSITE 둘 — 8 절점 · 중간절점이 모서리 가운데(1e-9)", mid_ok, cc)
        check("B-1 ★층 줄 원문 그대로(요소 1: 한 줄 · 요소 2: 두 줄 · 삼각형 3: 한 줄)",
              cc.get(1, ([], []))[1] == [PLY1] and cc.get(2, ([], []))[1] == [PLY1, PLY2] and cc.get(3, ([], []))[1] == [PLY2], cc)
        t6 = cc.get(3, ([], []))[0]   # Vol_I 꼴 N1 N2 N3 N3 m12 m23 m31 m31(2026-12-05 · 사용자 결정 G3 — 전엔 N1-N6 · 0 0)
        check("B-1 ★삼각형 COMPOSITE(tria6) — Vol_I 꼴 8 칸(N4 = N3 · N8 = N7 · 서로 다른 절점 6)",
              len(t6) == 8 and t6[3] == t6[2] and t6[7] == t6[6] and len(set(v for v in t6 if v)) == 6, cc.get(3))
        rc2, o2 = run(binary, d, "info", "q.k", "--strict")
        check("B-1 되읽기 info --strict rc 0", rc2 == 0, re.findall(r"\[ERROR\].*", o2)[:3])
        write(os.path.join(d, "dn.yaml"), "base_model: q.k\noutput: dn\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 2\n")
        rc, out = run(binary, d, "assemble", "dn.yaml")
        cc = comp_cards(block(read(os.path.join(d, "dn.k")) if rc == 0 else "", "*ELEMENT_SHELL_COMPOSITE"))
        check("B-1 ★elform 2 내림 — 4 절점 · 층 줄 그대로", rc == 0 and len(cc.get(1, ([], []))[0]) == 4 and cc.get(2, ([], []))[1] == [PLY1, PLY2],
              (rc, cc, out[-200:]))

        print("[B-2] fillet — 변환 옵션 육면체의 사면체 자식")
        write(os.path.join(d, "h.k"), deck_h8toh20_inverted())
        write(os.path.join(d, "f.yaml"), "base_model: h.k\noutput: f\noperations:\n  - type: fillet\n    target_pid: 1\n    radius: 0.001\n"
              "    smooth_iter: 0\n    fix_jacobian: true\n")
        rc, out = run(binary, d, "assemble", "f.yaml")
        t = read(os.path.join(d, "f.k")) if rc == 0 else ""
        rows = block(t, "*ELEMENT_SOLID_TET4TOTET10")
        xyz = nodes_of(t)
        tets = []
        for i in range(0, len(rows) - 1, 2):
            f1 = [int(rows[i][k:k + 8]) for k in range(0, 16, 8)]
            ns = [int(rows[i + 1][k:k + 8]) for k in range(0, 64, 8)]
            tets.append((f1, ns))
        check("B-2 rc 0(예전엔 「육면체를 사면체로 나누면 변환 옵션의 꼴이 맞지 않는다」 rc 1)", rc == 0, out[-300:])
        # 2026-12-05 사용자 결정 「새 파트 · 섹션으로 옮긴다」 — 자식은 새 PID 2(가장 큰 번호 다음 · 제목 conv_TET10 · ELFORM 17 섹션). 전엔 PID 1
        check("B-2 ★사면체 자식이 *ELEMENT_SOLID_TET4TOTET10 에 · 새 PID 2 · 4 절점 + N4 겹침 · 부피 양",
              len(tets) >= 1 and all(f1[1] == 2 and ns[4:] == [ns[3]] * 4 and tet_volume(xyz, ns) > 0 for f1, ns in tets), (rows, out[-200:]))
        check("B-2 ★새 파트 *PART 2(conv_TET10 · SECID 2 · MID 1) · *SECTION_SOLID 2 ELFORM 17",
              "conv_TET10\n%10d%10d%10d" % (2, 2, 1) in t and "*SECTION_SOLID\n%10d%10d" % (2, 17) in t, t[-600:])
        check("B-2 부모(EID 1)의 *ELEMENT_SOLID_H8TOH20 카드가 없다", not [r for r in block(t, "*ELEMENT_SOLID_H8TOH20") if r[:8].strip() == "1"],
              block(t, "*ELEMENT_SOLID_H8TOH20"))

        print("[B-3] restack · merge · meshfix — 부모가 모두 같은 변형이면 물려준다")
        write(os.path.join(d, "s.k"), deck_ortho_stack())
        rs = ("base_model: s.k\noutput: %s\noperations:\n  - type: restack\n    target_pid: 1\n    direction: z\n    layers:\n"
              "      - title: L1\n        thickness: 0.25\n        num_elements: 1\n" + MATCARD.replace("    ", "        ") +
              "      - title: L2\n        thickness: 0.25\n        num_elements: 1\n" + MATCARD.replace("    ", "        "))
        write(os.path.join(d, "r.yaml"), rs % "r")
        rc, out = run(binary, d, "assemble", "r.yaml")
        t = read(os.path.join(d, "r.k")) if rc == 0 else ""
        oc = ortho_cards(t)
        newc = [c for c in oc if int(c[0][8:16]) not in (1, 2)]
        check("B-3 ★restack — rc 0 · 새 층 요소 4 가 *ELEMENT_SOLID_ORTHO 에 A · D 원문 째 · 옛 파트 1 카드 없음",
              rc == 0 and len(newc) == 4 and all(c[2] == A_LINE and c[3] == D_LINE for c in newc) and
              not [c for c in oc if int(c[0][8:16]) == 1] and len(oc) == 6, (rc, oc, out[-300:]))
        rc2, o2 = run(binary, d, "info", "r.k", "--strict")
        check("B-3 restack 되읽기 info --strict rc 0", rc2 == 0, re.findall(r"\[ERROR\].*", o2)[:3])
        for tag, dl, why in (("rd", {2: "%16.6f%16.6f%16.6f" % (0.0, 0.0, 1.0)}, "덧카드가 다르다"),):
            write(os.path.join(d, tag + ".k"), deck_ortho_stack(dl))
            write(os.path.join(d, tag + ".yaml"), (rs % (tag + "_o")).replace("base_model: s.k", "base_model: %s.k" % tag))
            rc, out = run(binary, d, "assemble", tag + ".yaml")
            check("B-3 restack — %s → rc 1 · 「%s」 · 산출 없음" % (tag, why), rc == 1 and why in out and
                  not os.path.exists(os.path.join(d, tag + "_o.k")), (rc, out[-300:]))
        # ★D = 0(A1 = BETA 각) — 2026-12-05 부터 물려준다(사용자 결정 「둘 다 물려준다」 · tetremesh 와 같다). A1 이 0 이 아닌 꼴(1.0)과 0 인 꼴
        Z_LINE = "%16.6f%16.6f%16.6f" % (0.0, 0.0, 0.0)
        for tag, al in (("r0", A_LINE), ("r00", Z_LINE)):
            allz = {e: Z_LINE for e in (1, 2, 3, 4)}
            write(os.path.join(d, tag + ".k"), deck_ortho_stack(allz, {e: al for e in (1, 2, 3, 4)}))
            write(os.path.join(d, tag + ".yaml"), (rs % (tag + "_o")).replace("base_model: s.k", "base_model: %s.k" % tag))
            rc, out = run(binary, d, "assemble", tag + ".yaml")
            t = read(os.path.join(d, tag + "_o.k")) if rc == 0 else ""
            oc = ortho_cards(t)
            newc = [c for c in oc if int(c[0][8:16]) not in (1, 2)]
            check("B-3 ★restack — D = 0 · A %s → rc 0 · 새 층 요소 4 가 *ELEMENT_SOLID_ORTHO 에 A · D 원문 째 · 알림 없음" % al.split()[0],
                  rc == 0 and len(newc) == 4 and all(c[2] == al and c[3] == Z_LINE for c in newc) and "영벡터" not in out
                  and "BETA" not in out, (rc, oc, out[-300:]))
            check("B-3 restack D = 0 · A %s 되읽기 info --strict rc 0" % al.split()[0],
                  rc == 0 and run(binary, d, "info", tag + "_o.k", "--strict")[0] == 0)
        write(os.path.join(d, "mg.yaml"), "base_model: s.k\noutput: mg\noperations:\n  - type: merge\n    pids: [1, 2]\n    name: M\n    direction: 2\n")
        rc, out = run(binary, d, "assemble", "mg.yaml")
        t = read(os.path.join(d, "mg.k")) if rc == 0 else ""
        oc = ortho_cards(t)
        check("B-3 ★assemble merge — 합친 요소 2 가 *ELEMENT_SOLID_ORTHO 에 A · D 째 · 옛 카드 없음",
              rc == 0 and len(oc) == 2 and all(c[2] == A_LINE and c[3] == D_LINE and int(c[0][:8]) > 4 for c in oc), (rc, oc, out[-300:]))
        check("B-3 assemble merge 되읽기 info --strict rc 0", run(binary, d, "info", "mg.k", "--strict")[0] == 0)
        write(os.path.join(d, "z.k"), deck_ortho_stack({e: Z_LINE for e in (1, 2, 3, 4)}))
        write(os.path.join(d, "mgz.yaml"), "base_model: z.k\noutput: mgz\noperations:\n  - type: merge\n    pids: [1, 2]\n    name: M\n    direction: 2\n")
        rc, out = run(binary, d, "assemble", "mgz.yaml")
        oc = ortho_cards(read(os.path.join(d, "mgz.k")) if rc == 0 else "")
        check("B-3 ★assemble merge — D = 0 → rc 0 · 합친 요소 2 가 ORTHO 에 A · D 원문 째 · 알림 없음 · strict rc 0",
              rc == 0 and len(oc) == 2 and all(c[2] == A_LINE and c[3] == Z_LINE for c in oc) and "영벡터" not in out
              and run(binary, d, "info", "mgz.k", "--strict")[0] == 0, (rc, oc, out[-300:]))
        write(os.path.join(d, "ms.yaml"), "model: s.k\noutput: ms.k\ndirection: z\nmethod: vrh\nmerge:\n  - pids: [1, 2]\n    name: \"M\"\n")
        rc, out = run(binary, d, "merge", "ms.yaml")
        t = read(os.path.join(d, "ms.k")) if rc == 0 else ""
        oc = ortho_cards(t)
        check("B-3 ★단독 merge — 합친 요소 2 가 *ELEMENT_SOLID_ORTHO 에 A · D 째 · 옛 카드 · 덧줄 없음",
              rc == 0 and len(oc) == 2 and all(c[2] == A_LINE and c[3] == D_LINE and int(c[0][:8]) > 4 for c in oc), (rc, oc, out[-300:]))
        check("B-3 단독 merge 되읽기 info --strict rc 0", run(binary, d, "info", "ms.k", "--strict")[0] == 0)
        write(os.path.join(d, "msz.yaml"), "model: z.k\noutput: msz.k\ndirection: z\nmethod: vrh\nmerge:\n  - pids: [1, 2]\n    name: \"M\"\n")
        rc, out = run(binary, d, "merge", "msz.yaml")
        oc = ortho_cards(read(os.path.join(d, "msz.k")) if rc == 0 else "")
        check("B-3 ★단독 merge — D = 0 → rc 0 · 합친 요소 2 가 ORTHO 에 A · D 원문 째 · 알림 없음 · strict rc 0",
              rc == 0 and len(oc) == 2 and all(c[2] == A_LINE and c[3] == Z_LINE for c in oc) and "영벡터" not in out
              and run(binary, d, "info", "msz.k", "--strict")[0] == 0, (rc, oc, out[-300:]))
        # meshfix — 사면체 파트(생성기 arc 의 평판 사면체)를 모두 같은 방향의 ORTHO 로
        run(binary, d, "generate", "--dim-i", "8", "--dim-j", "3", "arc", "demo")
        L = read(os.path.join(d, "demo_flat_tet.k")).split("\n")
        i0 = next(k for k, l in enumerate(L) if l.startswith("*ELEMENT_SOLID"))
        i1 = next((k for k in range(i0 + 1, len(L)) if L[k].startswith("*")), len(L))
        cards = [l for l in L[i0 + 1:i1] if l.strip() and not l.startswith("$")]
        orth = ["*ELEMENT_SOLID_ORTHO"]
        for c in cards:
            orth += [c[:16], c[16:].rstrip(), A_LINE, D_LINE]
        L2 = L[:i0] + orth + L[i1:]
        write(os.path.join(d, "t.k"), "\n".join(L2))
        write(os.path.join(d, "mf.yaml"), "model: t.k\noutput: mo.k\npid: 1\nlc_target: 5.0\n")
        rc, out = run(binary, d, "meshfix", "mf.yaml")
        t = read(os.path.join(d, "mo.k")) if rc == 0 else ""
        oc = ortho_cards(t)
        old_e = {int(c[:8]) for c in cards}
        check("B-3 ★meshfix — 다시 짠 사면체가 *ELEMENT_SOLID_ORTHO 에 A · D 째(%d 옛 사면체) · 옛 카드 없음 · 맨 *ELEMENT_SOLID 에 파트 1 없음" % len(cards),
              rc == 0 and len(oc) > 0 and all(c[2] == A_LINE and c[3] == D_LINE and int(c[0][:8]) not in old_e for c in oc) and
              not [l for l in block(t, "*ELEMENT_SOLID") if len(l) >= 16 and l[8:16].strip() == "1"], (rc, len(oc), oc[:1], out[-300:]))
        check("B-3 meshfix 되읽기 info --strict rc 0", rc == 0 and run(binary, d, "info", "mo.k", "--strict")[0] == 0)
        # D = 0 의 ORTHO 사면체 파트 — meshfix(다시 짬) · tetremesh(다시 나눔) 모두 물려준다 · 알림 없음
        orth0 = ["*ELEMENT_SOLID_ORTHO"]
        for c in cards:
            orth0 += [c[:16], c[16:].rstrip(), A_LINE, Z_LINE]
        write(os.path.join(d, "t0.k"), "\n".join(L[:i0] + orth0 + L[i1:]))
        write(os.path.join(d, "mf0.yaml"), "model: t0.k\noutput: mo0.k\npid: 1\nlc_target: 5.0\n")
        rc, out = run(binary, d, "meshfix", "mf0.yaml")
        oc = ortho_cards(read(os.path.join(d, "mo0.k")) if rc == 0 else "")
        check("B-3 ★meshfix — D = 0 → rc 0 · 다시 짠 사면체가 ORTHO 에 A · D 원문 째 · 알림 없음 · strict rc 0",
              rc == 0 and len(oc) > 0 and all(c[2] == A_LINE and c[3] == Z_LINE and int(c[0][:8]) not in old_e for c in oc)
              and "영벡터" not in out and run(binary, d, "info", "mo0.k", "--strict")[0] == 0, (rc, len(oc), out[-300:]))
        write(os.path.join(d, "tr0.yaml"), "model: t0.k\noutput: tr0.k\nbackend: localimprove\nring_mode: node\nquality:\n  min_jacobian: 0.9\n")
        rc, out = run(binary, d, "tetremesh", "tr0.yaml")
        t = read(os.path.join(d, "tr0.k")) if rc == 0 else ""
        oc = ortho_cards(t)
        check("B-3 ★tetremesh — D = 0 → rc 0 · 사면체가 모두 ORTHO 에 A · D 원문 째(%d · 맨 *ELEMENT_SOLID 의 파트 1 없음) · 알림 없음" % len(oc),
              rc == 0 and len(oc) >= len(cards) and all(c[2] == A_LINE and c[3] == Z_LINE for c in oc) and "영벡터" not in out
              and not [l for l in block(t, "*ELEMENT_SOLID") if len(l) >= 16 and l[8:16].strip() == "1"], (rc, len(oc), out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:500])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
