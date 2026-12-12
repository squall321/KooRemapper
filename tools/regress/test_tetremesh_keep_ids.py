#!/usr/bin/env python3
# tetremesh 가 안 바뀐 사면체의 번호 · 절점 차례 · 변형 표지를 지키고 「Elements removed · added」 가 정말 바뀐 것만 세는지 보는 회귀 시험(δ8b 4-2)
"""tetremesh 안 바뀐 사면체는 번호 그대로 (2026-12-05 · δ8b 4-2 · 사용자 결정 「계속 모두 고친다」 — δ7b 가 찾은 「안 바뀐 사면체 번호를 다시 매김」).

왜 이 시험이 있나.

  RemeshOrchestrator 는 패치의 사면체를 모두 지우고 백엔드 산출을 가장 큰 번호 다음으로 끼웠다. 아무것도 안 바꾼 패치(localimprove 가
  옮기기 · 뒤집기 · 나눔을 하나도 받지 않았다 · TetGen 이 같은 사면체를 다시 지었다)도 번호가 다 바뀌어 그 번호를 가리키는 카드(세트 · 이력 ·
  초기 응력)가 어긋났고, 「Elements removed · added」 가 바뀌지 않은 사면체까지 셌다(흔든 Kuhn 4³ — removed 340 · added 340). 옵션 변형
  사면체(_ORTHO)가 든 패치는 아무것도 안 바뀌어도 「새 사면체로 바꿨다 — 부모가 섞여」 rc 1 이었다.
  이제 산출 사면체의 절점 넷이 원래 패치 요소와 같고 그 요소의 절점 차례로 적어도 방향이 같으며(짝 치환) 부호 부피의 부호가 원래와 같으면
  그 요소를 지우지 않는다 — 번호 · 절점 차례 · 파트 · 변형 표지가 그대로다(옮긴 절점의 자리만 바뀐다). 화면에 「Elements unchanged」 가 그 수를 센다.

무엇을 보나(두 빌드 — TetGen 없는 빌드의 backend: tetgen 은 localimprove 로 돈다).
  E-1  아무것도 안 바뀐 패치만 있는 덱(generate 의 납작한 사면체 덱 · 씨앗 둘 · node 고리 · localimprove) — rc 0 · removed 0 · added 0 ·
       unchanged = 패치 안 사면체 수 · 산출의 *NODE · *ELEMENT_SOLID 줄이 입력과 줄째 같다(차례까지). _ORTHO 사면체 하나가 그 패치에 들어도
       rc 0 · 그 요소가 제 번호로 *ELEMENT_SOLID_ORTHO 에 A · D 줄과 함께 남는다(예전 rc 1 「섞여」).
  E-2  흔든 Kuhn 6³ × 백엔드 둘 × 고리 둘 — 번호 규칙(아래 id_rules) · removed + unchanged = 패치 안 사면체 수(report_only) · unchanged > 0.
  E-3  iterate(quality_target 0.3) · 패치 여럿 — 번호 규칙.
  E-4  겉면까지 흔든 tetramesh(엉킨 덱) · tetgen + fallback: localimprove · 두 고리 — 번호 규칙(fallback 이 받은 패치도).
  E-5  모든 사면체가 같은 A · D 의 _ORTHO(흔든 Kuhn 4³) — 남은 사면체 · 새 사면체 모두 _ORTHO 블록에 A · D 줄 그대로 · 번호 규칙.
  E-6  안쪽 절점 넷을 크게 민 Kuhn 4³(L-4 의 덱 · node 고리 · 나눔 끔) — 매끄럽게 하기가 뒤집힌 사면체를 푼다. 절점 넷 · 차례가 그대로여도
       부호가 바뀐 사면체는 바뀐 것으로 센다(새 번호) · 번호 규칙.
  E-7  E-1 의 덱(I10=Y 로 옮김)에 번호 2147483647 인 요소(따로 떨어진 사면체)를 더한다 — 패치가 아무것도 바꾸지 않으면 새 번호를 내지
       않으니 rc 0(예전엔 패치를 통째로 새 번호로 바꾸려다 정수 상한으로 rc 1).
  E-8  늘인 팔면체(_ORTHO 사면체 넷 — 나눔이 긴 대각선을 가른다)에 맨 사면체 하나를 바깥 면에 붙인 덱 — 새 사면체 여덟은 지워진 부모(_ORTHO
       넷)의 키워드 · 덧카드를 물려받고 붙인 맨 사면체는 그대로 남는다(rc 0). 부모가 섞였는지는 지워지는 요소로만 가린다(예전엔 패치 전체로
       가려 rc 1 「섞여」).

  번호 규칙(id_rules) — 입력과 산출에 함께 있는 EID 는 절점 차례 · 파트가 입력 그대로 · 새 EID 는 모두 입력의 가장 큰 EID 위 · 「Elements
  removed」 = 입력에만 있는 EID 수 · 「Elements added」 = 산출에만 있는 EID 수 · 새 사면체가 지워진 사면체와 절점 넷이 같으면 방향(치환
  홀짝)이나 부피 부호가 달라야 한다(같으면 원래 번호로 남았어야 했다) · 남은 EID 는 부피 부호가 입력과 같다 · 산출의 EID 는 오름차순.

usage: test_tetremesh_keep_ids.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import test_tetremesh_localimprove as LI  # noqa: E402 — 흔든 Kuhn · 겉면까지 흔든 tetramesh 덱

FAILS, OKS = [], []
A_X = "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0)
D_Y = "%16.6f%16.6f%16.6f" % (0.0, 1.0, 0.0)


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], cwd=cwd, capture_output=True, text=True, timeout=900,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def count(out, label):
    m = re.search(r"%s:\s+(\d+)" % label, out)
    return int(m.group(1)) if m else -1


def histogram_total(out):
    m = re.search(r"quality histogram across (\d+) TETs", out)
    return int(m.group(1)) if m else -1


def read_mesh(path):
    """절점(번호 → 좌표) · 솔리드(EID → (PID, 서로 다른 절점 넷의 차례)) · 솔리드 EID 의 줄 차례 — 한 줄 꼴 · 두 줄 꼴 · 덧카드(_ORTHO)."""
    nodes, solids, order = {}, {}, []
    kw, pending, extra = None, None, 0
    for s in open(path, encoding="utf-8", errors="replace").read().split("\n"):
        if s.startswith("*"):
            kw, pending, extra = s.strip().upper(), None, 0
            continue
        if not s.strip() or s.lstrip().startswith("$"):
            continue
        if kw == "*NODE":
            nodes[int(s[0:8])] = (float(s[8:24]), float(s[24:40]), float(s[40:56]))
        elif kw and kw.startswith("*ELEMENT_SOLID"):
            if extra:   # _ORTHO 의 A · D 줄
                extra -= 1
                continue
            t = [int(v) for v in s.split()]
            if pending is not None:
                eid, pid, ids = pending[0], pending[1], t
                pending = None
                extra = 2 if kw.startswith("*ELEMENT_SOLID_ORTHO") else 0
            elif len(t) == 2:
                pending = t
                continue
            else:
                eid, pid, ids = t[0], t[1], t[2:]
            u = []
            for v in ids:
                if v and v not in u:
                    u.append(v)
            if len(u) == 4:
                solids[eid] = (pid, tuple(u))
                order.append(eid)
    return nodes, solids, order


def vol_sign(P, t):
    p = [P[q] for q in t]
    e1, e2, e3 = ([p[m][i] - p[0][i] for i in range(3)] for m in (1, 2, 3))
    v = (e1[0] * (e2[1] * e3[2] - e2[2] * e3[1]) + e1[1] * (e2[2] * e3[0] - e2[0] * e3[2])
         + e1[2] * (e2[0] * e3[1] - e2[1] * e3[0]))
    return (v > 0) - (v < 0)


def even(a, b):
    """b 가 a 의 짝 치환인가."""
    pos = [a.index(x) for x in b]
    inv = sum(1 for i in range(4) for k in range(i + 1, 4) if pos[i] > pos[k])
    return inv % 2 == 0


def id_rules(tag, inp, outk, out):
    """번호 규칙(머리말) — 하나라도 어긋나면 FAIL."""
    P0, A, _ = read_mesh(inp)
    P1, B, order = read_mesh(outk)
    both = set(A) & set(B)
    moved = [e for e in both if A[e] != B[e]]
    new = sorted(set(B) - set(A))
    gone = set(A) - set(B)
    top = max(A) if A else 0
    byset = {}
    for e in gone:
        byset.setdefault(frozenset(A[e][1]), []).append(e)
    missed = []
    for e in new:
        for g in byset.get(frozenset(B[e][1]), []):
            if even(A[g][1], B[e][1]) and vol_sign(P0, A[g][1]) == vol_sign(P1, B[e][1]):
                missed.append((g, e))
    removed, added = count(out, "Elements removed"), count(out, "Elements added")
    ok = check("%s — 남은 EID %d 는 절점 차례 · 파트 그대로(어긋남 %d) · 새 EID %d 개는 모두 입력 최대 %d 위"
               % (tag, len(both), len(moved), len(new), top),
               not moved and all(e > top for e in new), moved[:3] or new[:3])
    ok = check("%s — Elements removed %d = 사라진 EID %d · added %d = 새 EID %d" % (tag, removed, len(gone), added, len(new)),
               removed == len(gone) and added == len(new), out[-300:]) and ok
    ok = check("%s — 지워진 사면체와 같은 짝(절점 넷 · 방향 · 부피 부호)의 새 사면체 %d" % (tag, len(missed)), not missed, missed[:3]) and ok
    flipped = [e for e in both if vol_sign(P0, A[e][1]) != vol_sign(P1, B[e][1])]
    ok = check("%s — 남은 EID 의 부피 부호가 입력과 같다(바뀐 것 %d)" % (tag, len(flipped)), not flipped, flipped[:3]) and ok
    ok = check("%s — 산출의 솔리드 EID 오름차순" % tag, order == sorted(order), order[:5]) and ok
    return ok


def cfg(d, name, model, backend, mode, extra=""):
    open(os.path.join(d, name), "w").write(
        "model: %s\noutput: %s.k\nbackend: %s\nring_mode: %s\n%s" % (model, name[:-5], backend, mode, extra))
    return name


def blocks(path):
    out, kw = {}, None
    for line in open(path, encoding="utf-8", errors="replace").read().split("\n"):
        if line.startswith("*"):
            kw = line.split()[0].upper()
            out.setdefault(kw, [])
            continue
        if kw and line.strip() and not line.startswith("$"):
            out[kw].append(line.rstrip())
    return out


def ortho_kuhn(path, n=4, jiggle=0.45, seed=5):
    """흔든 Kuhn n³ — 모든 사면체가 같은 A(1 0 0) · D(0 1 0) 의 *ELEMENT_SOLID_ORTHO."""
    LI.kuhn_box(path, n, jiggle, seed)
    out, kw = [], None
    for s in open(path).read().split("\n"):
        if s.startswith("*"):
            kw = s.strip()
            out.append("*ELEMENT_SOLID_ORTHO" if kw == "*ELEMENT_SOLID" else s)
            continue
        if kw == "*ELEMENT_SOLID" and s.strip():
            out += [s[:16], s[16:].rstrip(), A_X, D_Y]
            continue
        out.append(s)
    open(path, "w").write("\n".join(out))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="tetremesh_keep_")
    try:
        print("E-1  아무것도 안 바뀐 패치만 있는 덱 — 산출의 절점 · 솔리드 줄이 입력과 같다")
        run(binary, d, "generate", "--dim-i", "20", "--dim-j", "5", "arc", "demo")
        shutil.copy(os.path.join(d, "demo_flat_tet.k"), os.path.join(d, "flat.k"))
        sel = "selection_mode: explicit_ids\nelement_ids: [1, 500]\n"
        rc, rep = run(binary, d, "tetremesh", cfg(d, "e1r.yaml", "flat.k", "localimprove", "node", sel + "report_only: true\n"))
        rc, out = run(binary, d, "tetremesh", cfg(d, "e1.yaml", "flat.k", "localimprove", "node", sel))
        n = histogram_total(rep)
        check("rc 0 · removed 0 · added 0 · unchanged %d = 패치 안 사면체 %d(예전엔 removed · added 가 그 수였다)"
              % (count(out, "Elements unchanged"), n),
              rc == 0 and n > 0 and count(out, "Elements removed") == 0 and count(out, "Elements added") == 0
              and count(out, "Elements unchanged") == n, out[-400:])
        if rc == 0:
            a, b = blocks(os.path.join(d, "flat.k")), blocks(os.path.join(d, "e1.k"))
            check("*NODE 줄 %d · *ELEMENT_SOLID 줄 %d 이 입력과 줄째 같다(차례까지)" % (len(b.get("*NODE", [])), len(b.get("*ELEMENT_SOLID", []))),
                  a.get("*NODE") == b.get("*NODE") and a.get("*ELEMENT_SOLID") == b.get("*ELEMENT_SOLID"))
        # _ORTHO 사면체 하나를 같은 패치에 넣는다(test_variant_elements F-2 와 같은 덱)
        L = open(os.path.join(d, "flat.k")).read().split("\n")
        i = next(k for k, l in enumerate(L) if l.startswith("*ELEMENT_SOLID"))
        j = next(k for k in range(i + 1, len(L)) if L[k].strip() and not L[k].startswith("$"))
        card = L[j]
        del L[j]
        end = L.index("*END")
        L[end:end] = ["*ELEMENT_SOLID_ORTHO", card[:16], card[16:].rstrip(), A_X, D_Y]
        open(os.path.join(d, "fo.k"), "w").write("\n".join(L))
        rc, out = run(binary, d, "tetremesh", cfg(d, "e1o.yaml", "fo.k", "localimprove", "face",
                                                  "selection_mode: explicit_ids\nelement_ids: [%d]\n" % int(card[:8])))
        rows = blocks(os.path.join(d, "e1o.k")).get("*ELEMENT_SOLID_ORTHO", []) if rc == 0 else []
        check("_ORTHO 사면체가 든 안 바뀐 패치 — rc 0(예전 rc 1 「섞여」) · 그 요소가 제 번호로 _ORTHO 블록에 A · D 줄과 함께",
              rc == 0 and rows == [card[:16].rstrip(), card[16:].rstrip(), A_X, D_Y], (rc, rows, out[-300:]))

        print("E-2  흔든 Kuhn 6³ — 백엔드 둘 × 고리 둘")
        LI.kuhn_box(os.path.join(d, "k6.k"), 6, 0.45, 5)
        for backend in ("localimprove", "tetgen"):
            for mode in ("node", "face"):
                tag = "%s · %s 고리" % (backend, mode)
                rc, rep = run(binary, d, "tetremesh", cfg(d, "k6r_%s_%s.yaml" % (backend, mode), "k6.k", backend, mode, "report_only: true\n"))
                name = cfg(d, "k6_%s_%s.yaml" % (backend, mode), "k6.k", backend, mode)
                rc, out = run(binary, d, "tetremesh", name)
                outk = os.path.join(d, name[:-5] + ".k")
                if check("%s — rc 0 · 산출" % tag, rc == 0 and os.path.exists(outk), out[-300:]):
                    id_rules(tag, os.path.join(d, "k6.k"), outk, out)
                    n, rm, un = histogram_total(rep), count(out, "Elements removed"), count(out, "Elements unchanged")
                    check("%s — removed %d + unchanged %d = 패치 안 사면체 %d · unchanged > 0" % (tag, rm, un, n),
                          n > 0 and rm + un == n and un > 0, out[-300:])

        print("E-3  iterate — 패치 여럿 · 단계 둘")
        name = cfg(d, "k6it.yaml", "k6.k", "localimprove", "node", "iterate:\n  quality_target: 0.3\n  max_iterations: 3\n")
        rc, out = run(binary, d, "tetremesh", name)
        if check("iterate — rc 0 · 산출", rc == 0 and os.path.exists(os.path.join(d, "k6it.k")), out[-300:]):
            P0, A, _ = read_mesh(os.path.join(d, "k6.k"))
            P1, B, order = read_mesh(os.path.join(d, "k6it.k"))
            moved = [e for e in set(A) & set(B) if A[e] != B[e]]
            new = sorted(set(B) - set(A))
            check("iterate — 남은 EID %d 는 그대로(어긋남 %d) · 새 EID %d 개는 입력 최대 위 · 오름차순"
                  % (len(set(A) & set(B)), len(moved), len(new)),
                  not moved and all(e > max(A) for e in new) and order == sorted(order) and len(set(A) & set(B)) > 0, moved[:3])

        print("E-4  겉면까지 흔든 tetramesh(엉킨 덱) — tetgen + fallback: localimprove")
        LI.jiggle_deck(os.path.join(REPO, "examples", "mesh", "tetramesh.k"), os.path.join(d, "tm.k"), 0.5, 0.8, 1)
        for mode in ("node", "face"):
            name = cfg(d, "tm_%s.yaml" % mode, "tm.k", "tetgen", mode, "fallback: localimprove\n")
            rc, out = run(binary, d, "tetremesh", name)
            outk = os.path.join(d, name[:-5] + ".k")
            if check("tetramesh · %s 고리 — rc 0 · 산출" % mode, rc == 0 and os.path.exists(outk), out[-300:]):
                id_rules("tetramesh · %s 고리 · fallback" % mode, os.path.join(d, "tm.k"), outk, out)

        print("E-5  모든 사면체가 같은 A · D 의 _ORTHO — 남은 것 · 새 것 모두 그 블록에")
        ortho_kuhn(os.path.join(d, "ok.k"))
        for backend in ("localimprove", "tetgen"):
            name = cfg(d, "ok_%s.yaml" % backend, "ok.k", backend, "node")
            rc, out = run(binary, d, "tetremesh", name)
            outk = os.path.join(d, name[:-5] + ".k")
            if check("_ORTHO · %s — rc 0 · 산출" % backend, rc == 0 and os.path.exists(outk), out[-300:]):
                id_rules("_ORTHO · %s" % backend, os.path.join(d, "ok.k"), outk, out)
                B = blocks(outk)
                rows = B.get("*ELEMENT_SOLID_ORTHO", [])
                cards = [rows[k:k + 4] for k in range(0, len(rows), 4)]
                check("_ORTHO · %s — 사면체가 모두 _ORTHO 블록에(%d · 맨 *ELEMENT_SOLID 줄 %d) · 요소마다 A · D 줄 그대로 · unchanged %d · added %d"
                      % (backend, len(cards), len(B.get("*ELEMENT_SOLID", [])), count(out, "Elements unchanged"), count(out, "Elements added")),
                      cards and not B.get("*ELEMENT_SOLID") and len(rows) % 4 == 0 and all(c[2] == A_X and c[3] == D_Y for c in cards)
                      and count(out, "Elements unchanged") > 0, out[-300:])

        print("E-6  안쪽 절점 넷을 크게 민 Kuhn 4³ — 부호가 바뀐 사면체는 바뀐 것으로 센다")
        LI.kuhn_box(os.path.join(d, "k4.k"), 4, 0.0, 1)
        L = open(os.path.join(d, "k4.k")).read().split("\n")
        at = L.index("*NODE")
        for (i, j, k), xyz in (((3, 1, 2), (3.3132, 1.6288, 1.2827)), ((2, 3, 1), (1.1486, 2.8321, 0.235)),
                               ((1, 2, 2), (1.8101, 1.9089, 1.4756)), ((2, 3, 3), (1.704, 2.8693, 3.2298))):
            q = 1 + i + 5 * (j + 5 * k)
            L[at + q] = "%8d%16.9e%16.9e%16.9e" % (q, *xyz)
        open(os.path.join(d, "k4.k"), "w").write("\n".join(L))
        name = cfg(d, "k4n.yaml", "k4.k", "localimprove", "node", "improve:\n  allow_subdivide: false\n")
        rc, out = run(binary, d, "tetremesh", name)
        outk = os.path.join(d, "k4n.k")
        if check("밀린 Kuhn 4³ — rc 0 · 산출", rc == 0 and os.path.exists(outk), out[-300:]):
            id_rules("밀린 Kuhn 4³", os.path.join(d, "k4.k"), outk, out)
            P0, A, _ = read_mesh(os.path.join(d, "k4.k"))
            P1, B, _ = read_mesh(outk)
            inv0 = [e for e in A if vol_sign(P0, A[e][1]) < 0]
            fixed = [e for e in inv0 if e not in B]
            check("밀린 Kuhn 4³ — 뒤집혔던 사면체 %d 가운데 %d 이 풀려 새 번호로(절점 넷 · 차례 그대로라도 부호가 바뀌었다)" % (len(inv0), len(fixed)),
                  inv0 and len(fixed) == len(inv0) and not [e for e in B if vol_sign(P1, B[e][1]) < 0], (inv0, fixed))

        print("E-7  번호 2147483647 인 요소가 있는 덱(I10=Y) — 아무것도 안 바뀐 패치는 새 번호를 내지 않는다")
        out_lines, kw, nmax = ["*KEYWORD I10=Y"], None, 0
        for ln in open(os.path.join(d, "flat.k")).read().split("\n"):
            if ln.startswith("*"):
                kw = ln.strip().upper()
                if kw != "*KEYWORD":
                    out_lines.append(ln)
                continue
            if kw == "*NODE" and ln.strip() and not ln.startswith("$"):
                nmax = max(nmax, int(ln[:8]))
                out_lines.append("%10d%s" % (int(ln[:8]), ln[8:56]))
            elif kw == "*ELEMENT_SOLID" and ln.strip() and not ln.startswith("$"):
                out_lines.append("".join("%10d" % int(v) for v in ln.split()))
            else:
                out_lines.append(ln)
        at = out_lines.index("*NODE") + 1
        out_lines[at:at] = ["%10d%16.6f%16.6f%16.6f" % (nmax + 1 + m, 1000.0 + x, y, z)
                            for m, (x, y, z) in enumerate(((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)))]
        at = out_lines.index("*ELEMENT_SOLID") + 1
        out_lines[at:at] = ["".join("%10d" % v for v in (2147483647, 2, nmax + 1, nmax + 2, nmax + 3, nmax + 4) + (nmax + 4,) * 4)]
        open(os.path.join(d, "top.k"), "w").write("\n".join(out_lines))
        rc, out = run(binary, d, "tetremesh", cfg(d, "e7.yaml", "top.k", "localimprove", "node", sel))
        check("rc 0 · removed 0 · added 0 · unchanged > 0 · 번호 2147483647 그대로(예전 rc 1 — 새 요소 번호가 상한을 넘는다)",
              rc == 0 and count(out, "Elements removed") == 0 and count(out, "Elements added") == 0 and count(out, "Elements unchanged") > 0
              and "2147483647" in open(os.path.join(d, "e7.k")).read(), out[-400:])

        print("E-8  _ORTHO 팔면체 + 맨 사면체 하나 — 새 사면체는 지워진 부모의 변형을 물려받고 맨 사면체는 그대로")
        P = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1.5), (0, 0, -1.5), (1.2, 1.2, 1.0)]
        L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i, *q) for i, q in enumerate(P, 1)] + ["*ELEMENT_SOLID_ORTHO"]
        for e, t in enumerate(((6, 5, 1, 3), (6, 5, 3, 2), (6, 5, 2, 4), (6, 5, 4, 1)), 1):
            L += ["%8d%8d" % (e, 1), "".join("%8d" % v for v in t + (t[3],) * 4), A_X, D_Y]
        plain = "%8d%8d" % (5, 1) + "".join("%8d" % v for v in (1, 3, 5, 7, 7, 7, 7, 7))   # 바깥 면 (1, 3, 5) 위 · 양의 부피
        L += ["*ELEMENT_SOLID", plain, "*PART", "octa", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 13), "*END"]
        open(os.path.join(d, "o5.k"), "w").write("\n".join(L) + "\n")
        rc, out = run(binary, d, "tetremesh", cfg(d, "o5r.yaml", "o5.k", "localimprove", "face", "quality:\n  min_jacobian: 0.3\n"))
        B = blocks(os.path.join(d, "o5r.k")) if rc == 0 and os.path.exists(os.path.join(d, "o5r.k")) else {}
        rows = B.get("*ELEMENT_SOLID_ORTHO", [])
        cards = [rows[k:k + 4] for k in range(0, len(rows), 4)]
        check("rc 0(예전 rc 1 「섞여」) · removed 4 · added 8 · unchanged 1 · 새 사면체 여덟이 _ORTHO 에 A · D 그대로 · 맨 사면체 EID 5 줄 그대로",
              rc == 0 and count(out, "Elements removed") == 4 and count(out, "Elements added") == 8 and count(out, "Elements unchanged") == 1
              and len(cards) == 8 and all(c[2] == A_X and c[3] == D_Y for c in cards) and B.get("*ELEMENT_SOLID") == [plain],
              (rc, len(cards), B.get("*ELEMENT_SOLID"), out[-400:]))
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
