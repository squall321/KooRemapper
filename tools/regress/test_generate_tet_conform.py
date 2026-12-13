#!/usr/bin/env python3
# generate 의 납작한 사면체 덱(*_flat_tet.k)이 이웃 칸과 맞물리는지(안쪽 면 공유 · 매달린 면 · 부피) · 저장소의 generate 산출 덱이 지금 generate 와 같은지 보는 회귀 시험(δ7b)
"""generate 사면체 덱의 맞물림 (2026-12-04 · δ7b · 사용자 결정 「칸마다 방향을 번갈아」).

왜 이 시험이 있나.

  generate 의 `*_flat_tet.k` 는 육면체 칸마다 같은 다섯 사면체 나눔(모서리 0 · 2 · 5 · 7 + 가운데 1-3-4-6)을 썼다. 그 나눔은 여섯 면을
  대각선 1-3 · 4-6 · 1-4 · 3-6 · 3-4 · 1-6 으로 나누므로 이웃 칸과 맞닿은 사각 면을 서로 다른 대각선으로 나눴다 — 안쪽 면이 한 번만 쓰이는
  틈 난 덱이다(저장소 wd_flat_tet.k 는 사면체 4000 에 한 번 쓰인 면 9600 · 겉면은 1920). tetremesh 꼭짓점 고리 패치가 그 틈을 건너 꼬집혔고
  TetGen 이 자기 교차로 실패했다(B18). 이제 (i+j+k) 가 홀수인 칸은 거울에 비춘 나눔(모서리 1 · 3 · 4 · 6 + 가운데 0-2-5-7)을 쓴다 —
  사면체 수는 그대로 칸마다 다섯.

무엇을 보나.
  G-1  generate(arc · waterdrop · teardrop × 칸 수 셋) — `*_flat_tet.k` 가 칸마다 사면체 다섯(그 칸의 꼭짓점만 쓴다 · 부피 합 = 칸 부피) ·
       모든 사면체 양의 부피 · 안쪽 면은 꼭 두 사면체가 나눠 쓴다(셋 넘게 쓰인 면 0) · 한 번 쓰인 면은 모두 상자 겉면 위(매달린 면 0) ·
       부피 합 = 상자 부피.
  G-2  저장소의 generate 산출 덱 일곱(wd_flat_tet.k · arc30_flat_tet.k · examples/arc30 · examples/assemble/box · examples/foldable_display ·
       test_data 둘)이 같은 인자의 generate 산출과 같다($ Date 줄 빼고) · 맞물린다.
  G-3  저장소의 스크립트 산출 사면체 덱(2026-12-05 · δ8b · 사용자 결정 「남은 틈 난 덱과 그 스크립트를 고친다」) — tests/integration/gen_tet4_bending.py
       가 칸의 짝 · 홀로 다섯 나눔을 번갈아(generate 와 같은 규칙) 짓는 3pt_bending_tet4.k 가 저장소 덱과 같고 맞물린다 · 그 덱에 matswap
       (matswap_rubber.yaml)을 건 3pt_bending_rubber.k 도 맞물리고 요소 블록이 같다. 예전 스크립트는 칸마다 같은 나눔이라 한 번 쓰인 면 960 가운데
       624 가 보 겉면이 아니었다.
       그 덱들의 산출 아홉(2026-12-11 · 사용자 결정 T-1 (가) 「요소 블록만 갈아 끼운다」) — implicit 산출 rubber_static_lv1 ~ 8/input.k 는
       3pt_bending_rubber.k 와, map 산출 examples/foldable_display/foldable_mapped_tet.k 는 foldable_flat_tet.k 와 요소 블록이 줄째 같고 맞물린다
       (굽힌 mapped 덱은 상자가 아니라 한 번 쓰인 면이 원천 flat_tet 의 한 번 쓰인 면 — 모두 상자 겉면 — 과 같은지로 본다). 예전엔 옛 원천의 요소
       블록을 그대로 실어 한 번 쓰인 면 가운데 겉면이 아닌 것이 624 · 42900 이었다.

usage: test_generate_tet_conform.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))

FAILS, OKS = [], []
FACES = ((1, 2, 3), (0, 3, 2), (0, 1, 3), (0, 2, 1))
# 저장소의 generate 산출 덱 — (경로, 형, dim-i, dim-j, dim-k)
REPO_DECKS = (("wd_flat_tet.k", "waterdrop", 80, 5, 2), ("arc30_flat_tet.k", "arc", 10, 10, 2),
              ("examples/arc30/arc30_flat_tet.k", "arc", 20, 10, 3), ("examples/assemble/box_flat_tet.k", "arc", 4, 4, 2),
              ("examples/foldable_display/foldable_flat_tet.k", "waterdrop", 50, 25, 3),
              ("test_data/arc_bent.k_flat_tet.k", "arc", 10, 5, 5), ("test_data/arc_test_flat_tet.k", "arc", 10, 5, 5))


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], cwd=cwd, capture_output=True, text=True, timeout=600,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def read(path):
    """절점(번호 → 좌표) · 솔리드(번호 → 서로 다른 절점들, 차례대로)."""
    nodes, els, kw, pending = {}, {}, None, None
    for s in open(path, encoding="utf-8", errors="replace").read().split("\n"):
        s = s.rstrip("\r")
        if s.startswith("*"):
            kw, pending = s.strip().upper(), None
            continue
        if not s.strip() or s.lstrip().startswith("$"):
            continue
        if kw == "*NODE":
            nodes[int(s[0:8])] = (float(s[8:24]), float(s[24:40]), float(s[40:56]))
        elif kw and kw.startswith("*ELEMENT_SOLID"):
            t = [int(v) for v in s.split()]
            if pending is not None:
                eid, ids, pending = pending[0], t, None
            elif len(t) == 2:
                pending = t
                continue
            else:
                eid, ids = t[0], t[2:]
            u = []
            for v in ids:
                if v and v not in u:
                    u.append(v)
            els[eid] = u
    return nodes, els


def vol(P, t):
    p = [P[q] for q in t]
    e1, e2, e3 = ([p[m][i] - p[0][i] for i in range(3)] for m in (1, 2, 3))
    return (e1[0] * (e2[1] * e3[2] - e2[2] * e3[1]) + e1[1] * (e2[2] * e3[0] - e2[0] * e3[2])
            + e1[2] * (e2[0] * e3[1] - e2[1] * e3[0])) / 6.0


def conform(tag, tet_path):
    """맞물림 — 양의 부피 · 셋 넘게 쓰인 면 0 · 한 번 쓰인 면은 상자 겉면 위 · 부피 합 = 상자 부피. (사면체 수, 맞물렸나) 를 돌려준다."""
    P, E = read(tet_path)
    tets = [t for t in E.values() if len(t) == 4]
    lo = [min(p[i] for p in P.values()) for i in range(3)]
    hi = [max(p[i] for p in P.values()) for i in range(3)]
    tol = 1e-9 * max(hi[i] - lo[i] for i in range(3))
    face, neg, total = {}, 0, 0.0
    for t in tets:
        v = vol(P, t)
        total += v
        neg += v <= 0
        for f in FACES:
            k = tuple(sorted(t[x] for x in f))
            face[k] = face.get(k, 0) + 1

    def on_box(k):
        return any(all(abs(P[q][i] - lo[i]) < tol for q in k) or all(abs(P[q][i] - hi[i]) < tol for q in k) for i in range(3))
    over = sum(1 for c in face.values() if c > 2)
    dangling = sum(1 for k, c in face.items() if c == 1 and not on_box(k))
    box = (hi[0] - lo[0]) * (hi[1] - lo[1]) * (hi[2] - lo[2])
    ok = check("%s — 사면체 %d · 음의 부피 %d · 셋 넘게 쓰인 면 %d · 겉면 밖 한 번 쓰인 면 %d · 부피 %.9g(상자 %.9g)"
               % (tag, len(tets), neg, over, dangling, total, box),
               tets and neg == 0 and over == 0 and dangling == 0 and abs(total - box) <= 1e-9 * box)
    return len(tets), ok


def cells(tag, flat_path, tet_path):
    """칸마다 사면체 다섯 — 사면체는 한 칸의 꼭짓점만 쓰고 그 칸의 다섯 부피 합이 칸 부피다."""
    P, H = read(flat_path)
    _, E = read(tet_path)
    hexes = [h for h in H.values() if len(h) == 8]
    at = {}
    for hid, h in enumerate(hexes):
        for q in h:
            at.setdefault(q, set()).add(hid)
    count, vsum, stray = {}, {}, 0
    for t in E.values():
        hit = set.intersection(*(at.get(q, set()) for q in t)) if len(t) == 4 else set()
        if len(hit) != 1:
            stray += 1
            continue
        hid = hit.pop()
        count[hid] = count.get(hid, 0) + 1
        vsum[hid] = vsum.get(hid, 0.0) + vol(P, t)

    def hexvol(h):
        c = [(h[0], h[1], h[3], h[4]), (h[1], h[2], h[3], h[6]), (h[1], h[4], h[5], h[6]), (h[3], h[4], h[6], h[7]), (h[1], h[3], h[4], h[6])]
        return sum(vol(P, t) for t in c)
    bad = sum(1 for hid, h in enumerate(hexes) if count.get(hid) != 5 or abs(vsum.get(hid, 0) - hexvol(h)) > 1e-9 * abs(hexvol(h)))
    return check("%s — 칸 %d 마다 사면체 다섯 · 그 칸의 꼭짓점만 · 부피 합 = 칸 부피(어긋난 칸 %d · 칸 밖 사면체 %d)"
                 % (tag, len(hexes), bad, stray), hexes and bad == 0 and stray == 0)


def conform_mapped(tag, tet_path, src_path):
    """굽힌 덱(map 산출)의 맞물림 — 상자가 아니라 겉면은 원천 납작한 덱으로 가른다: 양의 부피 · 셋 넘게 쓰인 면 0 ·
    한 번 쓰인 면이 원천의 한 번 쓰인 면(G-2 가 모두 상자 겉면 위인 것을 본다)과 같다."""
    def faces(path):
        P, E = read(path)
        tets = [t for t in E.values() if len(t) == 4]
        face, neg = {}, 0
        for t in tets:
            neg += vol(P, t) <= 0
            for f in FACES:
                k = tuple(sorted(t[x] for x in f))
                face[k] = face.get(k, 0) + 1
        return len(tets), face, neg
    n, face, neg = faces(tet_path)
    _, face_src, _ = faces(src_path)
    once = {k for k, c in face.items() if c == 1}
    once_src = {k for k, c in face_src.items() if c == 1}
    over = sum(1 for c in face.values() if c > 2)
    return check("%s — 사면체 %d · 음의 부피 %d · 셋 넘게 쓰인 면 %d · 원천의 겉면 밖 한 번 쓰인 면 %d · 원천 겉면 가운데 빠진 것 %d"
                 % (tag, n, neg, over, len(once - once_src), len(once_src - once)),
                 n and neg == 0 and over == 0 and once == once_src)


def element_block(path):
    """*ELEMENT_SOLID 블록의 줄 — 키워드 줄부터 다음 키워드 앞까지(주석 줄 포함 · 줄째 견준다)."""
    out = []
    for s in open(path, encoding="utf-8", errors="replace").read().split("\n"):
        if s.startswith("*"):
            if out:
                break
            if s.strip().upper().startswith("*ELEMENT_SOLID"):
                out.append(s)
            continue
        if out:
            out.append(s)
    return out


def body_lines(path):
    return [l for l in open(path, encoding="utf-8", errors="replace").read().split("\n") if not l.startswith("$ Date")]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="gen_tet_conform_")
    try:
        print("G-1  generate 의 *_flat_tet.k 가 맞물린다")
        for typ, di, dj, dk in (("arc", 6, 4, 3), ("waterdrop", 9, 3, 2), ("teardrop", 5, 5, 5), ("arc", 1, 1, 1), ("arc", 2, 1, 1)):
            prefix = "%s_%d%d%d" % (typ, di, dj, dk)
            rc, out = run(binary, d, "generate", "--dim-i", str(di), "--dim-j", str(dj), "--dim-k", str(dk), typ, prefix)
            tet = os.path.join(d, prefix + "_flat_tet.k")
            if not check("%s %d×%d×%d — rc 0 · 산출" % (typ, di, dj, dk), rc == 0 and os.path.exists(tet), out[-300:]):
                continue
            conform("%s %d×%d×%d" % (typ, di, dj, dk), tet)
            cells("%s %d×%d×%d" % (typ, di, dj, dk), os.path.join(d, prefix + "_flat.k"), tet)

        print("G-2  저장소의 generate 산출 덱 — 지금 generate 와 같고 맞물린다")
        for rel, typ, di, dj, dk in REPO_DECKS:
            prefix = "r_" + os.path.basename(rel).replace("_flat_tet.k", "").replace(".", "_")
            rc, out = run(binary, d, "generate", "--dim-i", str(di), "--dim-j", str(dj), "--dim-k", str(dk), typ, prefix)
            fresh = os.path.join(d, prefix + "_flat_tet.k")
            same = rc == 0 and os.path.exists(fresh) and body_lines(fresh) == body_lines(os.path.join(REPO, rel))
            check("%s — generate %s %d×%d×%d 산출과 같다($ Date 줄 빼고)" % (rel, typ, di, dj, dk), same, out[-200:])
            conform(rel, os.path.join(REPO, rel))

        print("G-3  저장소의 스크립트 산출 사면체 덱 — 스크립트 산출과 같고 맞물린다")
        os.makedirs(os.path.join(d, "tests", "integration"))
        p = subprocess.run([sys.executable, "-I", "-B", os.path.join(REPO, "tests", "integration", "gen_tet4_bending.py")], cwd=d,
                           capture_output=True, text=True, timeout=300)
        fresh = os.path.join(d, "tests", "integration", "3pt_bending_tet4.k")
        repo_tet = os.path.join(REPO, "tests", "integration", "3pt_bending_tet4.k")
        check("tests/integration/3pt_bending_tet4.k — gen_tet4_bending.py 산출과 같다",
              p.returncode == 0 and os.path.exists(fresh) and body_lines(fresh) == body_lines(repo_tet), p.stdout[-200:] + p.stderr[-200:])
        conform("tests/integration/3pt_bending_tet4.k", repo_tet)
        rubber = os.path.join(REPO, "tests", "integration", "3pt_bending_rubber.k")
        conform("tests/integration/3pt_bending_rubber.k", rubber)
        check("tests/integration/3pt_bending_rubber.k — 요소 블록이 3pt_bending_tet4.k 와 같다(matswap 은 요소를 건드리지 않는다)",
              read(rubber)[1] == read(repo_tet)[1])
        # 그 덱들의 산출 — 요소 블록만 원천의 새 블록으로 갈아 끼웠다(사용자 결정 T-1 (가) · 그 op 들은 요소 줄을 옮기기만 한다)
        for n in range(1, 9):
            rel = "tests/integration/rubber_static_lv%d/input.k" % n
            conform(rel, os.path.join(REPO, rel))
            check("%s — 요소 블록이 3pt_bending_rubber.k 와 줄째 같다(implicit 산출)" % rel,
                  element_block(os.path.join(REPO, rel)) == element_block(rubber))
        flat = os.path.join(REPO, "examples", "foldable_display", "foldable_flat_tet.k")
        mapped = os.path.join(REPO, "examples", "foldable_display", "foldable_mapped_tet.k")
        conform_mapped("examples/foldable_display/foldable_mapped_tet.k", mapped, flat)
        check("examples/foldable_display/foldable_mapped_tet.k — 요소 블록이 foldable_flat_tet.k 와 줄째 같다(map 산출)",
              element_block(mapped) == element_block(flat))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
