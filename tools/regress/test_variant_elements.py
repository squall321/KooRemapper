#!/usr/bin/env python3
# 옵션 변형 요소(ORTHO · DOF · H20 · TSHELL_BETA · COMPOSITE · 변환 옵션)를 공용 리더가 읽고 op 마다 그 카드를 맞게 옮기거나 거절하는지 보는 회귀 시험
"""옵션 변형 요소 — 리더 전체 확장(2026-12-04 · D17 사용자 결정 「리더 전체 확장」).

왜 이 시험이 있나.

  공용 리더(`KFileReader`)는 `*ELEMENT_SOLID` · `*ELEMENT_TSHELL` 맨 이름과 셸의 줄 수 변형만 메시에 담고, `*ELEMENT_SOLID_ORTHO` ·
  `_DOF` · `_H20`(절점 수 옵션) · `_H8TOH20`(변환 옵션) · `*ELEMENT_TSHELL_BETA` · `*ELEMENT_SHELL_COMPOSITE` · `*ELEMENT_TSHELL_COMPOSITE`
  는 건너뛰었다 — 3D 뷰어가 그 파트를 「있다」 고만 알리고 그리지 못했고, info · modelmeta 가 요소를 몰랐고, map 이 그 요소만 쓰는 절점을
  옮기지 않았고(「Orphan nodes passed through unchanged」 — 요소가 찌그러졌다), offset · bend 가 「파트가 없다」 로 멈췄고, cleanup-nodes 가
  COMPOSITE 층 줄의 PID · MID 를 절점으로 세어 되읽기에서 멈췄고, extract-parts 가 COMPOSITE 파트를 「요소가 없다」 로 거절했다.
  이제 리더가 그 요소를 담고(코너 · 2차 전체 절점 · 두께 셸 표지) 블록 키워드와 절점 카드 뒤 덧카드 원문을 `Mesh::elementVariants` 에 둔다.
  쓰는 쪽은 손대지 않은 카드를 바이트 그대로 옮기고, 절점을 바꿔 쓰는 op(disconnect)은 절점 줄만 고치고 덧카드를 둔다. 새 요소로 바꿔
  끼우거나 차수를 바꾸는 op(refine · convert · split · restack · merge · elform 내림 · tetremesh · meshfix)은 덧카드를 물려줄 규칙이 아직
  없어 rc 1 로 거절한다(예전엔 그 요소를 보지 못해 이웃 파트만 바꾼 어긋난 덱이 나갔다).

무엇을 보나.
  R-1 ★info — 변형 열셋을 요소로 센다 · 고아는 실제 안 쓴 절점만 · 참조 무결성(COMPOSITE 요소의 없는 PID 도 짚는다)
  R-2 ★`_TET4TOTET10`(ELFORM 16 파트) · `_H8TOH20`(ELFORM 23 파트) — 덱의 원래 절점대로(사면체 · 두 줄 카드). 예전 색인은 H8TOH20 을
      ELFORM 23 의 20 절점(세 줄)으로 세어 다음 카드를 삼켰다(유령 요소 · 「파트 미정의」)
  R-3 ★surfmesh — 변형 파트 일곱이 다 그려진다 · skipped.unread_elements 가 비었다
  W-1 ★map — 평판의 일부 요소를 `_ORTHO` 로 옮긴 덱의 절점 좌표가 맨 덱의 것과 같다(예전엔 그 요소만 쓰는 절점을 옮기지 않았다) ·
      ORTHO 블록 그대로 · 그 번호가 맨 `*ELEMENT_SOLID` 에 다시 나가지 않는다
  W-1b ★map — 평판 요소 셋을 `_H20`(중간절점은 모서리 가운데) · ELFORM 23 맨 두 카드로 — 중간절점도 옮긴다(옮긴 코너의 가운데와
      1e-5 안 · 「Orphan nodes passed through」 없음) · 카드에 절점 스물 그대로(예전엔 중간절점을 옮기지 않았고 맨 카드는 코너 여덟의 한
      줄 꼴로 써 중간절점이 덱에서 빠졌다 · `_H20` 은 2차 쓰기 관문에서 rc 1)
  W-2 ★disconnect — `_ORTHO` 파트를 떼면 그 카드의 절점 줄만 새 절점으로, A · D 줄은 그대로(예전엔 「붙은 면이 없다」)
  W-3 ★offset · bend — `_ORTHO` 파트를 대상으로 rc 0(예전엔 「파트가 없다」)
  W-4 ★cleanup-nodes — COMPOSITE 덱이 rc 0(예전엔 층 줄의 PID · MID 를 절점으로 세어 되읽기 rc 1)
  W-5 ★extract-parts — COMPOSITE 파트를 뽑는다 · 층 줄 그대로 · 층 MID(파트 MID 와 다른)의 재질도 싣는다
  W-6 ★matswap · matdb — COMPOSITE 층이 쓰는 MID 는 지우지 않는다(matdb 의 고아 재질 지우기도)
  W-7 ★unfold — 굽은 덱의 육면체 셋을 `_ORTHO` 로 — 펴고 그 카드(A · D 줄)째 쓴다(예전엔 그 요소를 몰라 「격자가 아니다」 rc 1) · _H20 은
      펼친 뒤 모서리 가운데에 중간절점을 다시 둔다(2026-12-04 — 같은 날 앞 판은 rc 1 · 그 앞은 코너 여덟만 `_H20` 아래 썼다)
  W-8 ★bend · squeeze(단독 · assemble) · indent · warpage(deform) · applyfold — 2차 솔리드(`_H20` 파트 904 · ELFORM 23 맨 두 카드 파트 911)의 중간절점도 옮긴다:
      중간절점 셋마다 같은 자리의 쌍둥이 절점(같은 파트의 `_H8TOH20` 작은 육면체 꼭짓점)을 두고 — 자리의 함수인 변형은 둘을 같은 곳으로
      옮겨야 한다(예전엔 코너만 모아 중간절점이 제자리에 남았다 — 요소가 찌그러졌다 · rc 0)
  F-1b convert hex20 — 이미 2차인 _H20 은 그대로 둔다(rc 0 · 덱 바이트 그대로 · 2026-12-23 우리가 쓰는 꼴이 되면서 — 그 전엔 rc 1)
  F-1 ★refine · split(_DOF) · restack(2차 _H20) · merge(assemble · 단독 — 부모 키워드가 갈린다) — 물려줄 뜻이 정해지지 않은 변형이 대상이면
      rc 1 · 까닭 · 산출 없음(물려주는 것은 test_variant_inherit — 2026-12-04)
  F-2 tetremesh — `_ORTHO` 사면체 하나가 맨 사면체와 같은 패치에 들어도 그 패치가 아무것도 바꾸지 않으면 rc 0 · 그 요소가 제 번호로
      `_ORTHO` 블록에 A · D 줄과 함께 남는다(2026-12-05 · δ8b 4-2 — 안 바뀐 사면체는 번호 · 표지 그대로. 예전엔 패치를 통째로 새 번호로 바꿔
      「섞여」 rc 1 이었다 · 정말 바뀐 사면체의 부모가 섞이면 rc 1 은 test_tetremesh_inherit V-3 · V-4) · meshfix — 그 파트에 변형 요소가 있으면 rc 1

usage: test_variant_elements.py <KooRemapper 바이너리>
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
KR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NB, EB, PB = 900000, 900000, 900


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


def variant_blocks(x0=100.0):
    """(덱 줄, {키워드: [요소 카드 줄 묶음]}) — 파트 902-908 · 요소 9002xx … · 절점 9000xx(파트마다 2 × 1 × 1 육면체 격자)."""
    L = ["*NODE"]
    n = [NB]
    coords = {}

    def node(x, y, z):
        n[0] += 1
        L.append("%8d%16.6f%16.6f%16.6f" % (n[0], x, y, z))
        coords[n[0]] = (x, y, z)
        return n[0]
    grids = {}
    for p in range(1, 9):
        g = {}
        for k in range(2):
            for j in range(2):
                for i in range(3):
                    g[(i, j, k)] = node(x0 + (p - 1) * 3.0 + i, j, k)
        grids[p] = g

    def hexn(g, i):
        return [g[(i, 0, 0)], g[(i + 1, 0, 0)], g[(i + 1, 1, 0)], g[(i, 1, 0)],
                g[(i, 0, 1)], g[(i + 1, 0, 1)], g[(i + 1, 1, 1)], g[(i, 1, 1)]]
    h = hexn(grids[4], 0)
    edges = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    mids = [node(*[(coords[h[a]][q] + coords[h[b]][q]) / 2 for q in range(3)]) for a, b in edges]
    cards = {}

    def blk(kw, cs):
        L.append(kw)
        for c in cs:
            L.extend(c)
        cards[kw] = cs
    P = lambda k: PB + k
    E = lambda k: EB + k
    blk("*ELEMENT_SOLID_ORTHO", [["%8d%8d" % (E(200 + i), P(2)), "".join("%8d" % v for v in hexn(grids[2], i)),
                                  "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0), "%16.6f%16.6f%16.6f" % (0.0, 1.0, 0.0)] for i in (0, 1)])
    blk("*ELEMENT_SOLID_DOF", [["%8d%8d" % (E(300 + i), P(3)), "".join("%8d" % v for v in hexn(grids[3], i)),
                                "".join("%8d" % 0 for _ in range(8))] for i in (0, 1)])
    allv = h + mids
    blk("*ELEMENT_SOLID_H20", [["%8d%8d" % (E(400), P(4)), "".join("%8d" % v for v in allv[:10]),
                                "".join("%8d" % v for v in allv[10:20])]])
    blk("*ELEMENT_TSHELL_BETA", [["%8d%8d" % (E(500 + i), P(5)) + "".join("%8d" % v for v in hexn(grids[5], i)),
                                  "%16.6f" % (30.0 + i)] for i in (0, 1)])
    g6 = grids[6]
    blk("*ELEMENT_SHELL_COMPOSITE", [["%8d%8d" % (E(600 + i), P(6)) + "".join(
        "%8d" % v for v in (g6[(i, 0, 0)], g6[(i + 1, 0, 0)], g6[(i + 1, 1, 0)], g6[(i, 1, 0)])),
        "%10d%10.4f%10.2f%10s%10d%10.4f%10.2f" % (P(10), 0.25, 0.0, "", P(10), 0.25, 90.0),
        "%10d%10.4f%10.2f" % (P(10), 0.5, 45.0)] for i in (0, 1)])
    blk("*ELEMENT_TSHELL_COMPOSITE", [["%8d%8d" % (E(700 + i), P(7)) + "".join("%8d" % v for v in hexn(grids[7], i)),
                                       "%10d%10.4f%10.2f%10s%10d%10.4f%10.2f" % (P(10), 0.5, 0.0, "", P(10), 0.5, 90.0)]
                                      for i in (0, 1)])
    blk("*ELEMENT_SOLID_H8TOH20", [["%8d%8d" % (E(800 + i), P(8)), "".join("%8d" % v for v in hexn(grids[8], i))] for i in (0, 1)])
    secs = {2: ("*SECTION_SOLID", 1), 3: ("*SECTION_SOLID", 1), 4: ("*SECTION_SOLID", 23), 5: ("*SECTION_TSHELL", 1),
            7: ("*SECTION_TSHELL", 1), 8: ("*SECTION_SOLID", 23)}
    for p in range(2, 9):
        L += ["*PART", "vpart%d" % p, "%10d%10d%10d" % (P(p), P(p), P(9))]
    for p, (kw, ef) in secs.items():
        L += [kw, "%10d%10d" % (P(p), ef)]
    L += ["*SECTION_SHELL", "%10d%10d" % (P(6), 16), "%10.3f" % 1.0]
    for m in (P(9), P(10)):
        L += ["*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (m, 7.85e-9, 210000.0, 0.3)]
    return L, cards


def with_variants(deck_text):
    L, cards = variant_blocks()
    lines = deck_text.split("\n")
    at = next(i for i, l in enumerate(lines) if l.startswith("*END"))
    return "\n".join(lines[:at] + L + lines[at:]), cards


def mat_ids(text):
    """*MAT_ 블록 첫 데이터 줄의 MID 들(주석 줄은 건너뛴다)."""
    out, kw, first = set(), None, False
    for l in text.split("\n"):
        if l.startswith("*"):
            kw, first = l.split()[0].upper(), True
            continue
        if kw and kw.startswith("*MAT_") and first and l.strip() and not l.startswith("$"):
            first = False
            t = l[:10].strip()
            if t.isdigit():
                out.add(int(t))
    return out


def present(text, cards):
    """키워드마다 (그대로 남은 카드 수, 카드 수)."""
    return {k: (sum(1 for g in v if "\n".join(g) in text), len(v)) for k, v in cards.items()}


BOX = ("output: box.k\nlx: 2.0\nly: 1.0\nlz: 1.0\nnx: 2\nny: 1\nnz: 1\nrho: 7.85e-9\nE: 210000.0\nnu: 0.3\n"
       "mid: 1\nsecid: 1\npid: 1\npart_title: BOX\n")
MAT = ("    material_card: |\n      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n"
       "           @MID@  7.85E-09  2.10E+05       0.3\n")


def stage(binary, root, tag):
    d = os.path.join(root, tag)
    os.makedirs(d)
    write(os.path.join(d, "box.yaml"), BOX)
    run(binary, d, "generate", "box", "box.yaml")
    txt, cards = with_variants(read(os.path.join(d, "box.k")))
    write(os.path.join(d, "m.k"), txt)
    return d, cards


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="variant_")
    try:
        print("[R 리더]")
        d, cards = stage(binary, root, "r1")
        rc, out = run(binary, d, "info", "m.k", "--strict")
        m = re.search(r"Elements:\s+(\d+)", out)
        check("★R-1 info — 맨 솔리드 2 + 변형 13 = 요소 15 · rc 0 · 참조 무결성 OK",
              rc == 0 and m and int(m.group(1)) == 15 and "참조 무결성 OK" in out, (rc, m and m.group(1), out[-400:]))
        orph = re.search(r"Orphan nodes:\s+(\d+)", out)
        check("R-1 고아 — 안 쓰는 격자 하나(12) · 파트 4(H20 은 요소 하나 — 격자 절점 4) · 6(셸은 아랫면만 — 6) = 22",
              orph and int(orph.group(1)) == 22, orph and orph.group(1))
        bad = read(os.path.join(d, "m.k")).replace("%8d%8d" % (EB + 600, PB + 6), "%8d%8d" % (EB + 600, 977))
        write(os.path.join(d, "bad.k"), bad)
        rc, out = run(binary, d, "info", "bad.k", "--strict")
        check("R-1 COMPOSITE 요소의 없는 PID 977 을 짚는다 · rc 1", rc == 1 and "파트 977 이 정의되지 않았습니다" in out, out[-300:])

        d = os.path.join(root, "r2")
        os.makedirs(d)
        tet = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i + 1, *p) for i, p in enumerate(
            [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1)])]
        tet += ["*ELEMENT_SOLID_TET4TOTET10", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in (1, 2, 3, 4, 4, 4, 4, 4)),
                "%8d%8d" % (2, 1) + "".join("%8d" % v for v in (2, 3, 4, 5, 5, 5, 5, 5)),
                "*PART", "tets", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 16),
                "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
        write(os.path.join(d, "t.k"), "\n".join(tet) + "\n")
        rc, out = run(binary, d, "info", "t.k", "--strict")
        m = re.search(r"Elements:\s+(\d+)", out)
        check("★R-2 _TET4TOTET10(ELFORM 16) — 옛 한 줄 꼴 사면체 2 개 · 유령 없음 · rc 0",
              rc == 0 and m and int(m.group(1)) == 2 and "정의되지 않았" not in out, (rc, out[-300:]))
        d2, _ = stage(binary, root, "r2b")
        rc, out = run(binary, d2, "info", "m.k", "--strict")
        check("★R-2 _H8TOH20(ELFORM 23) — 두 줄 카드 둘(원래 절점) · 다음 카드를 삼키지 않는다(「파트 미정의」 없음)",
              rc == 0 and "정의되지 않았" not in out, out[-300:])

        write(os.path.join(d2, "sm.yaml"), "model: m.k\noutput: v\nmax_triangles: 8000000\n")
        rc, out = run(binary, d2, "surfmesh", "sm.yaml")
        js = json.load(open(os.path.join(d2, "v_surfmesh.json"))) if rc == 0 else {}
        got = {p["pid"]: p["triangle_count"] for p in js.get("parts", [])}
        want = {1: 20, 902: 20, 903: 20, 904: 12, 905: 20, 906: 4, 907: 20, 908: 20}
        check("★R-3 surfmesh — 변형 파트 일곱을 다 그린다 %s · unread_elements 비었다" % want,
              rc == 0 and got == want and js["skipped"]["unread_elements"] == {}, (rc, got, js.get("skipped")))

        print("[W 옮기기 · 바꿔 쓰기]")
        d = os.path.join(root, "w1")
        os.makedirs(d)
        run(binary, d, "generate", "--dim-i", "20", "--dim-j", "5", "arc", "demo")
        L = read(os.path.join(d, "demo_flat_fine.k")).split("\n")
        i = next(k for k, l in enumerate(L) if l.startswith("*ELEMENT_SOLID"))
        data, j = [], i + 1
        while len(data) < 3:
            if L[j].startswith("$") or not L[j].strip():
                j += 1
                continue
            data.append((j, L[j]))
            j += 1
        orth = ["*ELEMENT_SOLID_ORTHO"]
        for _jj, l in data:
            orth += [l[:16], l[16:].rstrip(), "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0), "%16.6f%16.6f%16.6f" % (0.0, 0.0, 1.0)]
        for jj, _ in reversed(data):
            del L[jj]
        end = L.index("*END")
        L[end:end] = orth
        write(os.path.join(d, "flat_ortho.k"), "\n".join(L))
        rc1, _ = run(binary, d, "map", "demo_bent.k", "demo_flat_fine.k", "plain.k")
        rc2, out = run(binary, d, "map", "demo_bent.k", "flat_ortho.k", "ortho.k")

        def nodes(path):
            nd, kw = {}, None
            for l in read(path).split("\n"):
                if l.startswith("*"):
                    kw = l.split()[0]
                    continue
                if kw == "*NODE" and l.strip() and not l.startswith("$"):
                    nd[int(l[:8])] = l[8:56]
            return nd
        same = rc1 == 0 and rc2 == 0 and nodes(os.path.join(d, "plain.k")) == nodes(os.path.join(d, "ortho.k"))
        check("★W-1 map — _ORTHO 로 옮긴 요소의 절점도 옮긴다(절점 좌표가 맨 덱의 산출과 같다 · 「Orphan nodes passed through」 없음)",
              same and "passed through unchanged" not in out, (rc1, rc2, out[-300:]))
        if rc2 == 0:
            o = read(os.path.join(d, "ortho.k"))
            # A · D 줄은 형상과 함께 돌린다(2026-12-04 · 「형상과 함께 돌린다」 — 값은 test_ortho_rotation O-1 이 잰다). Card 1 · 절점 줄은 원문
            check("W-1 ORTHO 블록의 Card 1 · 절점 줄이 원본 그대로(A · D 는 돌린다) · 블록 하나",
                  all("\n".join(orth[1 + 4 * k:3 + 4 * k]) in o for k in range(3)) and o.count("*ELEMENT_SOLID_ORTHO") == 1,
                  o[o.find("*ELEMENT_SOLID_ORTHO"):][:300])
            plain_ids = []
            kw = None
            for l in o.split("\n"):
                if l.startswith("*"):
                    kw = l.strip()
                    continue
                if kw == "*ELEMENT_SOLID" and l.strip() and not l.startswith("$"):
                    plain_ids.append(int(l[:8]))
            check("W-1 그 번호(1 · 2 · 3)가 맨 *ELEMENT_SOLID 에 다시 나가지 않는다(두 번 정의 없음)",
                  not ({1, 2, 3} & set(plain_ids)) and len(plain_ids) == 3997, (sorted(set(plain_ids) & {1, 2, 3}), len(plain_ids)))

        # W-1b map — 2차 솔리드(_H20 변형 · ELFORM 23 맨 카드)의 중간절점도 옮긴다
        for mode in ("h20", "plain"):
            dd = os.path.join(root, "w1b" + mode)
            os.makedirs(dd)
            run(binary, dd, "generate", "--dim-i", "20", "--dim-j", "5", "arc", "demo")
            L = read(os.path.join(dd, "demo_flat_fine.k")).split("\n")
            xyz, kw = {}, None
            for l in L:
                if l.startswith("*"):
                    kw = l.split()[0]
                    continue
                if kw == "*NODE" and l.strip() and not l.startswith("$"):
                    xyz[int(l[:8])] = [float(l[8 + 16 * q:24 + 16 * q]) for q in range(3)]
            i = next(k for k, l in enumerate(L) if l.startswith("*ELEMENT_SOLID"))
            data, j = [], i + 1
            while len(data) < 3:
                if not L[j].startswith("$") and L[j].strip():
                    data.append(j)
                j += 1
            nid, extra_nodes, conns = max(xyz) + 1000, [], []
            blk = ["*ELEMENT_SOLID_H20" if mode == "h20" else "*ELEMENT_SOLID"]
            for jj in data:
                t = L[jj].split()
                c = [int(x) for x in t[2:10]]
                allv = list(c)
                for a, b in ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)):
                    nid += 1
                    extra_nodes.append("%8d%16.6f%16.6f%16.6f" % ((nid,) + tuple((xyz[c[a]][q] + xyz[c[b]][q]) / 2 for q in range(3))))
                    allv.append(nid)
                conns.append(allv)
                blk += ["%8d%8d" % (int(t[0]), int(t[1]) if mode == "h20" else 77), "".join("%8d" % v for v in allv[:10]),
                        "".join("%8d" % v for v in allv[10:])]
            for jj in reversed(data):
                del L[jj]
            k = L.index("*NODE") + 1
            while not L[k].startswith("*"):
                k += 1
            L[k:k] = extra_nodes
            end = L.index("*END")
            L[end:end] = blk + ([] if mode == "h20" else ["*PART", "p77", "%10d%10d%10d" % (77, 77, 1), "*SECTION_SOLID", "%10d%10d" % (77, 23)])
            write(os.path.join(dd, "flat_2nd.k"), "\n".join(L))
            rc, out = run(binary, dd, "map", "demo_bent.k", "flat_2nd.k", "o.k")
            o = read(os.path.join(dd, "o.k")) if rc == 0 else ""
            on, kw = {}, None
            for l in o.split("\n"):
                if l.startswith("*"):
                    kw = l.split()[0]
                    continue
                if kw == "*NODE" and l.strip() and not l.startswith("$"):
                    on[int(l[:8])] = [float(l[8 + 16 * q:24 + 16 * q]) for q in range(3)]
            dev = []
            for allv in conns:
                for m, (a, b) in zip(allv[8:], ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))):
                    if m in on and allv[a] in on and allv[b] in on:
                        dev.append(max(abs(on[m][q] - (on[allv[a]][q] + on[allv[b]][q]) / 2) for q in range(3)))
            cards = ["".join("%8d" % v for v in allv[:10]) + "\n" + "".join("%8d" % v for v in allv[10:]) for allv in conns]
            check("★W-1b map — %s 중간절점 36 개를 옮긴다(옮긴 코너 가운데와 1e-5 안) · 카드에 절점 스물 그대로 · 고아 통과 없음" %
                  ("_H20 변형" if mode == "h20" else "ELFORM 23 맨 두 카드"),
                  rc == 0 and len(dev) == 36 and max(dev) < 1e-5 and all(c in o for c in cards) and "passed through unchanged" not in out,
                  (rc, len(dev), max(dev) if dev else None, out[-300:]))
            if mode == "h20":
                rc1, out1 = run(binary, dd, "map", "demo_bent.k", "flat_2nd.k", "o1.k", "--single")
                o1 = read(os.path.join(dd, "o1.k")) if rc1 == 0 else ""
                strip = lambda t: [l for l in t.split("\n") if not l.startswith("$")]
                check("W-1b map --single(순차 길) — 산출이 병렬 길과 같다(주석 줄 빼고)", rc1 == 0 and strip(o1) == strip(o), (rc1, out1[-300:]))

        d = os.path.join(root, "w2")
        os.makedirs(d)
        t = read(os.path.join(KR, "examples", "disconnect", "two_hex_2part.k"))
        t = t.replace("       2       2       5       6       7       8       9      10      11      12\n", "")
        ortho_card = ("*ELEMENT_SOLID_ORTHO\n       2       2\n       5       6       7       8       9      10      11      12\n"
                      "             1.0             0.0             0.0\n             0.0             1.0             0.0\n")
        t = t.replace("*PART\nLayer 1", ortho_card + "*PART\nLayer 1", 1)
        write(os.path.join(d, "m.k"), t)
        write(os.path.join(d, "dc.yaml"), "base_model: m.k\noutput: o\noperations:\n  - type: disconnect\n    mode: mefem\n"
                                          "    target_pid: 0\n    failure_strain: 0.085\n")
        rc, out = run(binary, d, "disconnect", "dc.yaml")
        o = read(os.path.join(d, "o.k")) if rc == 0 else ""
        blk = o[o.find("*ELEMENT_SOLID_ORTHO"):].split("\n")[:5] if o else []
        check("★W-2 disconnect — _ORTHO 카드의 Card 1 그대로 · 절점 줄의 아랫면 넷이 새 절점 · A · D 줄 그대로",
              rc == 0 and len(blk) == 5 and blk[1] == "       2       2" and blk[3:5] == [
                  "             1.0             0.0             0.0", "             0.0             1.0             0.0"]
              and [int(blk[2][k:k + 8]) for k in range(32, 64, 8)] == [9, 10, 11, 12]
              and all(int(blk[2][k:k + 8]) > 12 for k in range(0, 32, 8)), (rc, blk, out[-300:]))

        d, cards = stage(binary, root, "w3")
        write(os.path.join(d, "o.yaml"), "base_model: m.k\noutput: o\noperations:\n  - type: offset\n    source_pid: 902\n"
                                         "    element_type: solid\n    thickness: 0.5\n    num_layers: 1\n    offset_direction: +z\n"
                                         "    connection_mode: none\n    new_pid: 10\n" + MAT)
        rc, out = run(binary, d, "offset", "o.yaml")
        check("★W-3 offset — _ORTHO 파트 902 를 원천으로 rc 0 · 변형 카드 그대로(예전엔 「Source PID 902 not found」)",
              rc == 0 and all(a == b for a, b in present(read(os.path.join(d, "o.k")), cards).values()), (rc, out[-300:]))
        write(os.path.join(d, "b.yaml"), "base_model: m.k\noutput: b\nmaterial:\n  E: 210000\n  nu: 0.3\noperations:\n  - type: bend\n"
                                         "    target_pid: 902\n    plane: xy\n    mode: deform\n    source: formula\n"
                                         "    expression: \"0.1 * sin(pi*x1/L1)\"\n")
        rc, out = run(binary, d, "bend", "b.yaml")
        # bend 는 `_ORTHO` 의 A · D 를 요소 틀과 함께 돌린다(2026-12-04 — test_ortho_rotation O-3) — ORTHO 카드는 Card 1 · 절점 줄만 견준다
        kept = {k: ([g[:2] for g in v] if k == "*ELEMENT_SOLID_ORTHO" else v) for k, v in cards.items()}
        check("★W-3 bend — _ORTHO 파트 902 를 대상으로 rc 0 · 변형 카드 그대로(ORTHO 는 Card 1 · 절점 줄 — 예전엔 「Part(s) 902 not found」)",
              rc == 0 and all(a == b for a, b in present(read(os.path.join(d, "b.k")), kept).values()), (rc, out[-300:]))

        write(os.path.join(d, "cn.yaml"), "model: m.k\noutput: c.k\nmode: safe\n")
        rc, out = run(binary, d, "cleanup-nodes", "cn.yaml")
        check("★W-4 cleanup-nodes — COMPOSITE 덱 rc 0 · 변형 카드 그대로(예전엔 층 줄의 PID · MID 를 절점으로 세어 되읽기 rc 1)",
              rc == 0 and all(a == b for a, b in present(read(os.path.join(d, "c.k")), cards).values()), (rc, out[-300:]))

        write(os.path.join(d, "ep.yaml"), "model: m.k\noutput: e.k\nparts: [906, 907]\n")
        rc, out = run(binary, d, "extract-parts", "ep.yaml")
        e = read(os.path.join(d, "e.k")) if rc == 0 else ""
        check("★W-5 extract-parts — COMPOSITE 파트 둘을 뽑는다 · 카드(Card 1 · 층) 그대로(예전엔 「고른 파트에 요소가 없다」)",
              rc == 0 and present(e, {k: cards[k] for k in ("*ELEMENT_SHELL_COMPOSITE", "*ELEMENT_TSHELL_COMPOSITE")})
              == {"*ELEMENT_SHELL_COMPOSITE": (2, 2), "*ELEMENT_TSHELL_COMPOSITE": (2, 2)}, (rc, out[-300:]))
        check("W-5 층 MID 910(파트 MID 909 와 다르다)의 재질도 싣는다",
              rc == 0 and {909, 910} <= mat_ids(e), sorted(mat_ids(e)))

        # W-6 matswap — 파트 1 의 MID 1 을 바꾸되 COMPOSITE 층이 MID 1 을 쓰면 지우지 않는다
        d6 = os.path.join(root, "w6")
        os.makedirs(d6)
        shutil.copy(os.path.join(KR, "examples", "matswap", "rubber.k"), os.path.join(d6, "rubber.k"))
        t = read(os.path.join(d, "m.k")).replace("%10d%10.4f%10.2f%10s%10d%10.4f%10.2f" % (PB + 10, 0.25, 0.0, "", PB + 10, 0.25, 90.0),
                                                 "%10d%10.4f%10.2f%10s%10d%10.4f%10.2f" % (1, 0.25, 0.0, "", PB + 10, 0.25, 90.0))
        write(os.path.join(d6, "m.k"), t)
        write(os.path.join(d6, "s.yaml"), "model: m.k\noutput: s.k\nswaps:\n  - bundle: rubber.k\n    pid: 1\n")
        rc, out = run(binary, d6, "matswap", "s.yaml")
        s_ = read(os.path.join(d6, "s.k")) if os.path.exists(os.path.join(d6, "s.k")) else ""
        check("★W-6 matswap — COMPOSITE 층이 쓰는 MID 1 의 정의를 지우지 않는다(「Removed *MAT_ MID=1」 없음 · *MAT_ELASTIC 1 남는다)",
              rc == 0 and "Removed *MAT_ MID=1 " not in out and 1 in mat_ids(s_), (rc, sorted(mat_ids(s_)), out[-400:]))

        # W-6b matdb — 파트가 없는 재질(고아)을 지우는 길이 COMPOSITE 층만 쓰는 MID 910 은 남긴다
        d7 = os.path.join(root, "w6b")
        os.makedirs(os.path.join(d7, "materials"))
        shutil.copy(os.path.join(KR, "materials", "material_db.json"), os.path.join(d7, "materials", "material_db.json"))
        shutil.copy(os.path.join(d, "m.k"), os.path.join(d7, "m.k"))
        write(os.path.join(d7, "md.yaml"), "model: m.k\noutput: md.k\nmat_type: MAT_ELASTIC\nmaterials:\n  - mid: 1\n    match: \"SUS304\"\n")
        rc, out = run(binary, d7, "matdb", "md.yaml")
        md = read(os.path.join(d7, "md.k")) if os.path.exists(os.path.join(d7, "md.k")) else ""
        check("★W-6b matdb — COMPOSITE 층만 쓰는 MID 910 을 고아로 지우지 않는다",
              rc == 0 and 910 in mat_ids(md), (rc, sorted(mat_ids(md)), out[-300:]))

        # W-7 unfold — 굽은 덱의 첫 육면체 셋을 변형으로(ORTHO 는 편다 · H20 은 중간절점을 못 지어 거절)
        for mode in ("ortho", "h20"):
            d8 = os.path.join(root, "w7" + mode)
            os.makedirs(d8)
            run(binary, d8, "generate", "--dim-i", "20", "--dim-j", "5", "arc", "demo")
            L = read(os.path.join(d8, "demo_bent.k")).split("\n")
            xyz, kw = {}, None
            for l in L:
                if l.startswith("*"):
                    kw = l.split()[0]
                    continue
                if kw == "*NODE" and l.strip() and not l.startswith("$"):
                    xyz[int(l[:8])] = [float(l[8 + 16 * q:24 + 16 * q]) for q in range(3)]
            i = next(k for k, l in enumerate(L) if l.startswith("*ELEMENT_SOLID"))
            data, j = [], i + 1
            while len(data) < 3:
                if not L[j].startswith("$") and L[j].strip():
                    data.append(j)
                j += 1
            nid, extra_nodes = max(xyz) + 1000, []
            blk = ["*ELEMENT_SOLID_ORTHO" if mode == "ortho" else "*ELEMENT_SOLID_H20"]
            for jj in data:
                t = L[jj].split()
                c = [int(x) for x in t[2:10]]
                if mode == "ortho":
                    blk += ["%8d%8d" % (int(t[0]), int(t[1])), "".join("%8d" % v for v in c),
                            "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0), "%16.6f%16.6f%16.6f" % (0.0, 0.0, 1.0)]
                    continue
                allv = list(c)
                for a, b in ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)):
                    nid += 1
                    extra_nodes.append("%8d%16.6f%16.6f%16.6f" % ((nid,) + tuple((xyz[c[a]][q] + xyz[c[b]][q]) / 2 for q in range(3))))
                    allv.append(nid)
                blk += ["%8d%8d" % (int(t[0]), int(t[1])), "".join("%8d" % v for v in allv[:10]), "".join("%8d" % v for v in allv[10:])]
            for jj in reversed(data):
                del L[jj]
            k = L.index("*NODE") + 1
            while not L[k].startswith("*"):
                k += 1
            L[k:k] = extra_nodes
            end = L.index("*END")
            L[end:end] = blk
            write(os.path.join(d8, "bent_v.k"), "\n".join(L))
            rc, out = run(binary, d8, "unfold", "bent_v.k", "flat_v.k")
            f = read(os.path.join(d8, "flat_v.k")) if os.path.exists(os.path.join(d8, "flat_v.k")) else ""
            if mode == "ortho":
                at = f.find("*ELEMENT_SOLID_ORTHO\n")
                rows = f[at:].split("\n")[1:13] if at >= 0 else []
                # A · D 줄은 펴는 형상과 함께 돌린다(2026-12-04 — test_ortho_rotation O-2 가 값을 잰다) — 여기서는 카드 꼴(넉 줄씩)만
                check("★W-7 unfold — _ORTHO 육면체 셋을 펴고 그 키워드 · 덧카드(A · D 줄)째 쓴다(예전엔 「격자가 아니다」 rc 1)",
                      rc == 0 and f.count("*ELEMENT_SOLID_ORTHO") == 1 and len(rows) == 12
                      and all(len(rows[q].split()) == 3 for q in (2, 3, 6, 7, 10, 11)), (rc, rows, out[-300:]))
            else:
                # 2026-12-04 사용자 결정 「권고 없던 셋 — 셋 다 짓는다」 — 펼친 뒤 모서리 가운데에 중간절점을 다시 둔다(값은
                #   test_second_order_tshell_ops U-2 가 잰다) — 여기서는 _H20 블록에 카드 셋 · 카드마다 세 줄(Card 1 · 절점 열 · 열)
                at = f.find("*ELEMENT_SOLID_H20\n")
                rows = [r for r in (f[at:].split("\n")[1:] if at >= 0 else []) if r and not r.startswith("$")]
                rows = rows[:next((q for q, r in enumerate(rows) if r.startswith("*")), len(rows))]
                check("★W-7 unfold — _H20 육면체 셋을 펴고 중간절점을 다시 둔다(rc 0 · *ELEMENT_SOLID_H20 에 카드 셋 · 카드마다 세 줄)",
                      rc == 0 and len(rows) == 9 and all(len(rows[q].split()) == 10 for q in (1, 2, 4, 5, 7, 8)), (rc, rows[:4], out[-300:]))

        # W-8 절점을 옮기는 op — 2차 솔리드의 중간절점도(쌍둥이 절점과 같은 곳으로)
        d9 = os.path.join(root, "w8")
        os.makedirs(d9)
        base = read(os.path.join(d, "m.k")).split("\n")
        xyz, kw = {}, None
        for l in base:
            if l.startswith("*"):
                kw = l.split()[0]
                continue
            if kw == "*NODE" and l.strip() and not l.startswith("$"):
                xyz[int(l[:8])] = [float(l[8 + 16 * q:24 + 16 * q]) for q in range(3)]
        g = cards["*ELEMENT_SOLID_H20"][0]
        h20 = [int(g[1][8 * k:8 * k + 8]) for k in range(10)] + [int(g[2][8 * k:8 * k + 8]) for k in range(10)]
        nid = max(xyz) + 100
        new_nodes, blocks, twins = [], [], {904: [], 911: []}

        def mk(p):
            nonlocal_n[0] += 1
            new_nodes.append("%8d%16.6f%16.6f%16.6f" % ((nonlocal_n[0],) + tuple(p)))
            xyz[nonlocal_n[0]] = list(p)
            return nonlocal_n[0]
        nonlocal_n = [nid]
        # 파트 911 — ELFORM 23 맨 두 카드 하나(x 130 ~ 131)
        cx = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
        c911 = [mk((130.0 + a, float(b), float(c))) for a, b, c in cx]
        e12 = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))
        p911 = c911 + [mk([(xyz[c911[a]][q] + xyz[c911[b]][q]) / 2 for q in range(3)]) for a, b in e12]
        blocks += ["*ELEMENT_SOLID", "%8d%8d" % (EB + 911, PB + 11), "".join("%8d" % v for v in p911[:10]), "".join("%8d" % v for v in p911[10:])]
        # 쌍둥이 — 중간절점 셋(아래 모서리 1-2 · 위 모서리 7-8 · 세로 모서리 2-6)마다 같은 자리 절점을 꼭짓점 1 로 둔 작은 육면체(안쪽으로 0.05)
        tw = []
        eid = EB + 950
        for pid, allv in ((904, h20), (911, p911)):
            ctr = [sum(xyz[n][q] for n in allv[:8]) / 8 for q in range(3)]
            for k in (0, 6, 9):
                m = allv[8 + k]
                p0 = xyz[m]
                dvec = [(ctr[q] - p0[q]) * 0.05 for q in range(3)]
                t1 = mk(p0)
                corners = [t1] + [mk([p0[q] + dvec[q] * f[q] for q in range(3)]) for f in
                                  ((1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))]
                eid += 1
                tw += ["%8d%8d" % (eid, PB + pid % 100), "".join("%8d" % v for v in corners)]
                twins[pid].append((m, t1))
        blocks += ["*ELEMENT_SOLID_H8TOH20"] + tw
        blocks += ["*PART", "plain23", "%10d%10d%10d" % (PB + 11, PB + 11, PB + 9), "*SECTION_SOLID", "%10d%10d" % (PB + 11, 23)]
        k = base.index("*NODE") + 1
        while not base[k].startswith("*"):
            k += 1
        base[k:k] = new_nodes
        end = base.index("*END")
        base[end:end] = blocks
        write(os.path.join(d9, "m.k"), "\n".join(base))
        write(os.path.join(d9, "warp.dat"), "10 20 40 20 10\n20 50 100 50 20\n40 100 200 100 40\n20 50 100 50 20\n10 20 40 20 10\n")

        def node_xyz(path):
            nd, kw = {}, None
            for l in read(path).split("\n"):
                if l.startswith("*"):
                    kw = l.split()[0]
                    continue
                if kw == "*NODE" and l.strip() and not l.startswith("$"):
                    nd[int(l[:8])] = [float(l[8 + 16 * q:24 + 16 * q]) for q in range(3)]
            return nd
        for pid in (904, 911):
            x0 = min(xyz[n][0] for n in (h20 if pid == 904 else p911)[:8])
            runs = {
                "bend": ("bend", "b.yaml", "b.k", "base_model: m.k\noutput: b\nmaterial:\n  E: 210000\n  nu: 0.3\noperations:\n  - type: bend\n"
                         "    target_pid: %d\n    plane: xy\n    mode: deform\n    source: formula\n    expression: \"0.1 * sin(pi*x1/L1)\"\n" % (PB + pid % 100)),
                "squeeze": ("squeeze", "s.yaml", "s.k", "parts:\n  - pid: %d\n    eps_x: -0.02\n    eps_y: -0.01\n    eps_z: 0.01\n"
                            "material:\n  E: 210000.0\n  nu: 0.3\n" % (PB + pid % 100)),
                "indent": ("indent", "i.yaml", "i.k", "base_model: m.k\noutput: i\noperations:\n  - type: indent\n    target_pid: %d\n    plane: xy\n"
                           "    direction: -z\n    depth: 0.2\n    r1: 0.3\n    r2: 0.6\n    bottom_ratio: 0.0\n    stress: false\n    shape:\n"
                           "      type: polygon\n      points:\n        - [%g, 0.3]\n        - [%g, 0.3]\n        - [%g, 0.7]\n        - [%g, 0.7]\n"
                           % (PB + pid % 100, x0 + 0.3, x0 + 0.7, x0 + 0.7, x0 + 0.3)),
                "asm-sq": ("assemble", "a.yaml", "a.k", "base_model: m.k\noutput: a\nmaterial:\n  E: 210000\n  nu: 0.3\noperations:\n"
                           "  - type: squeeze\n    target_pid: %d\n    eps_x: -0.02\n    eps_y: -0.01\n    eps_z: 0.01\n" % (PB + pid % 100)),
                "fold": ("applyfold", "f.yaml", "f.k", "model: m.k\ngroups: g.yaml\noutput: f\n"),
                "warpage": ("warpage", "w.yaml", "w.k", "base_model: m.k\noutput: w\nmaterial:\n  E: 210000\n  nu: 0.3\noperations:\n  - type: warpage\n"
                            "    target_pid: %d\n    dat_file: warp.dat\n    plane: xy\n    deflection_axis: +z\n    unit: mm\n    mode: deform\n"
                            % (PB + pid % 100)),
            }
            write(os.path.join(d9, "g.yaml"), "groups:\n  - parts: [%d]\n    angle: 30\n    axis: [0, 0, 1]\n    pivot: [%g, 0, 0]\n"
                                              "    slide: 0\n" % (PB + pid % 100, x0))
            for name, (op, y, outk, text) in runs.items():
                write(os.path.join(d9, y), text)
                args = (op, "m.k", y, outk[:-2]) if op == "squeeze" else (op, y)
                rc, out = run(binary, d9, *args)
                o = node_xyz(os.path.join(d9, outk)) if rc == 0 and os.path.exists(os.path.join(d9, outk)) else {}
                pairs = twins[pid]
                same = bool(o) and all(max(abs(o[m][q] - o[t][q]) for q in range(3)) < 1e-6 for m, t in pairs)
                moved = bool(o) and any(max(abs(o[m][q] - xyz[m][q]) for q in range(3)) > 1e-6 for m, _ in pairs)
                check("★W-8 %-7s %s — 중간절점 셋이 쌍둥이 절점과 같은 곳(1e-6) · 옮겨졌다" %
                      (name, "_H20 파트 904" if pid == 904 else "ELFORM 23 맨 카드 파트 911"),
                      rc == 0 and same and moved,
                      (rc, [(m, o.get(m), o.get(t)) for m, t in pairs][:2] if o else None, out[-300:]))
                if os.path.exists(os.path.join(d9, outk)):
                    os.remove(os.path.join(d9, outk))

        print("[F 덧카드를 물려줄 규칙이 없는 op — 거절]")
        # 2026-12-04(변형 요소 물려주기 규칙) — refine · split · convert · elform 은 물려줄 뜻이 정해진 변형(_ORTHO · 변환 옵션 · 셸 COMPOSITE ·
        # 차수 바꿈)을 물려준다(test_variant_inherit). 여기는 뜻이 정해지지 않은 것만 — _DOF 쪼개기 · restack · merge
        ops = [
            ("refine", "  - type: refine\n    target_pid: 903\n    ratio: 2\n"),
            ("split", "  - type: split\n    target_pid: 903\n    divisions: 2\n"),
            # restack 은 부모가 모두 같은 변형이면 물려준다(2026-12-04 · δ6a 설계 「권고대로 모두」 — test_variant_b_rules B-3) — 여기는 2차 _H20(904)
            ("restack", "  - type: restack\n    target_pid: 904\n    direction: z\n    layers:\n      - title: L1\n        thickness: 0.5\n"
                        "        num_elements: 1\n" + MAT.replace("    ", "        ")),
            ("merge", "  - type: merge\n    pids: [902, 903]\n    name: M\n    direction: 2\n"),
        ]
        for name, op in ops:
            dd, _ = stage(binary, root, "f_" + name)
            write(os.path.join(dd, "a.yaml"), "base_model: m.k\noutput: o\nmaterial:\n  E: 210000.0\n  nu: 0.3\noperations:\n" + op)
            rc, out = run(binary, dd, "assemble", "a.yaml")
            check("★F-1 assemble %-8s — 변형 파트 대상 → rc 1 · 「옵션 변형 요소」 · 산출 없음" % name,
                  rc == 1 and "옵션 변형 요소" in out and not os.path.exists(os.path.join(dd, "o.k")), (rc, out[-300:]))
        dd, _ = stage(binary, root, "f_hex20")
        write(os.path.join(dd, "a.yaml"), "base_model: m.k\noutput: o\nmaterial:\n  E: 210000.0\n  nu: 0.3\noperations:\n  - type: hex20\n    target_pid: 904\n")
        rc, out = run(binary, dd, "assemble", "a.yaml")
        check("★F-1b convert hex20 — 이미 2차인 _H20 파트 → rc 0 · 「already second-order」 · 덱 바이트 그대로", rc == 0 and
              "(1 already second-order — unchanged)" in out and read(os.path.join(dd, "o.k")) == read(os.path.join(dd, "m.k")), (rc, out[-300:]))
        dd, _ = stage(binary, root, "f_merge_sa")
        write(os.path.join(dd, "mg.yaml"), "model: m.k\noutput: o.k\ndirection: z\nmethod: vrh\nmerge:\n  - pids: [902, 903]\n"
                                           "    name: M\n")
        rc, out = run(binary, dd, "merge", "mg.yaml")
        check("★F-1 단독 merge — _ORTHO · _DOF 파트 → rc 1 · 「옵션 변형 요소」 · 산출 없음",
              rc == 1 and "옵션 변형 요소" in out and not os.path.exists(os.path.join(dd, "o.k")), (rc, out[-300:]))

        dd = os.path.join(root, "f2")
        os.makedirs(dd)
        run(binary, dd, "generate", "--dim-i", "20", "--dim-j", "5", "arc", "demo")
        L = read(os.path.join(dd, "demo_flat_tet.k")).split("\n")
        i = next(k for k, l in enumerate(L) if l.startswith("*ELEMENT_SOLID"))
        j = next(k for k in range(i + 1, len(L)) if L[k].strip() and not L[k].startswith("$"))
        card = L[j]
        del L[j]
        end = L.index("*END")
        L[end:end] = ["*ELEMENT_SOLID_ORTHO", card[:16], card[16:].rstrip(), "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0),
                      "%16.6f%16.6f%16.6f" % (0.0, 1.0, 0.0)]
        write(os.path.join(dd, "t.k"), "\n".join(L))
        # face 고리 — 이웃 맨 사면체가 꼭 같은 패치에 든다(node 고리는 다양체 고침이 씨앗만 남길 수 있다 — 그러면 부모가 하나라 물려준다)
        write(os.path.join(dd, "t.yaml"), "model: t.k\noutput: to.k\nbackend: localimprove\nselection_mode: explicit_ids\n"
                                          "ring_mode: face\nelement_ids: [%d]\n" % int(card[:8]))
        rc, out = run(binary, dd, "tetremesh", "t.yaml")
        orth = []
        if rc == 0 and os.path.exists(os.path.join(dd, "to.k")):
            kw = None
            for ln in read(os.path.join(dd, "to.k")).split("\n"):
                if ln.startswith("*"):
                    kw = ln.strip().upper()
                elif kw == "*ELEMENT_SOLID_ORTHO" and ln.strip() and not ln.startswith("$"):
                    orth.append(ln.rstrip())
        check("F-2 tetremesh — _ORTHO 사면체가 든 패치를 localimprove 가 바꾸지 않으면 rc 0 · 「Elements removed: 0」 · 그 요소가 제 번호로 "
              "_ORTHO 블록에 A · D 줄과 함께(예전 rc 1 「섞여」)",
              rc == 0 and re.search(r"Elements removed:\s+0\b", out) is not None
              and orth == [card[:16].rstrip(), card[16:].rstrip(), "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0), "%16.6f%16.6f%16.6f" % (0.0, 1.0, 0.0)],
              (rc, orth, out[-300:]))
        write(os.path.join(dd, "mf.yaml"), "model: t.k\noutput: mo.k\npid: 1\nlc_target: 5.0\n")
        rc, out = run(binary, dd, "meshfix", "mf.yaml")
        check("F-2 meshfix — 그 파트에 _ORTHO 요소가 있으면 rc 1 · 「옵션 변형 요소」 · 산출 없음",
              rc == 1 and "옵션 변형 요소" in out and not os.path.exists(os.path.join(dd, "mo.k")), (rc, out[-300:]))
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
