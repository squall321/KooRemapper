#!/usr/bin/env python3
# tetremesh 패치가 서로 겹치지 않는지 · TetGen 백엔드가 꼭짓점 고리 · 틈 난 덱 · 엉킨 덱에서 살아 돌고 부피를 지키는지 보는 회귀 시험(B18)
"""tetremesh 패치 · TetGen 백엔드 (2026-12-04 · B18 사용자 결정 「다양체 고침까지 짓는다」 · TetGen 「배포에 켠다」).

왜 이 시험이 있나.

  δ5 가 TetGen 을 켜고 재니 `ring_mode: node` + tetgen 이 흔든 사면체 덱 6/6 에서 힙 손상(SIGABRT · SIGSEGV)으로 죽었다.
  ASan 으로 판 까닭(2026-12-04).
    · 죽음은 TetGen 1.6.0 의 실패 길이다 — 경계가 자기 교차하면(「boundary self-intersection」) 던지기 전에 반쯤 지은 메시를
      out 에 쓰는데 outsubfaces(out) 가 잡은 trifacelist(subfaces->items × 3) 너머를 쓴다(heap-buffer-overflow · tetgen.cxx 34458).
      같은 길이 작업 폴더에 tetgen-tmpfile_skipped.node · .face 를 남겼다. → 스위치 F(면 · 모서리 출력 없음)로 그 길을 건너뛴다.
    · 그 길에 들어선 것은 꼭짓점 고리 패치였다 — `generate` 의 납작한 사면체 덱(저장소 wd_flat_tet.k · arc30_flat_tet.k …)은 칸마다
      같은 다섯 사면체 나눔이라 이웃 칸의 면 대각선이 엇갈린 틈 난 덱이었다(2026-12-04 δ7b 부터 칸마다 방향을 번갈아 맞물린다 — P-6 은
      옛 나눔의 덱을 이 시험이 지어 쓴다). 면 고리는 틈을 못 건너 한 칸에 머물지만 꼭짓점 고리는 틈을
      건너 엇갈린 두 삼각형을 같이 경계로 넘겼고, 그 패치 경계는 다양체도 아니다. → 꼭짓점 고리 패치의 다양체 고침(채우기 · 덜기).
  재다가 함께 본 기존 결함 둘(두 고리 모두 · 두 백엔드 모두).
    · 패치가 서로 겹쳤다 — 뒤 패치의 고리가 앞 패치의 요소까지 넓혀 그 자리를 둘이 다시 채웠다(흔든 tetramesh 부피 521.6 → 766.2 ·
      셋 넘는 사면체가 나눠 쓴 면 24522 · rc 0). → 앞 패치가 가진 요소는 뒤 패치가 넘보지 않는다.
    · TetGen 이 안 쓴 입력 점을 버리며 번호를 다시 매겼다(스위치 J 없이) — 출력 i 번 점이 입력 i 번 절점이 아니게 되어 남의 좌표를
      절점에 쓰고 새 사면체를 엉뚱한 절점에 이었다(「new nodes=-1」 · 뒤집힌 사면체 37 · rc 0). → J · 점 수가 줄면 그 패치를 쓰지 않는다.

무엇을 보나.
  P-1 · P-2  두 고리에서 패치가 겹치지 않는다 — report_only 의 「패치 안 사면체 수」 와 실제로 지운 요소 수 + 그대로 남긴 요소 수(2026-12-05
             부터 안 바뀐 사면체는 원래 번호로 남고 「Elements unchanged」 가 센다 — test_tetremesh_keep_ids)가 같다(localimprove · 늘 있다).
  T-1        backend: tetgen — TetGen 을 넣지 않은 빌드는 경고 한 줄(「이 빌드에는 TetGen 이 없다 — localimprove 로 돈다」) 뒤 localimprove 로
             돌고 산출이 backend: localimprove 와 같다($ Date 줄 빼고 · 2026-12-04 사용자 결정 「localimprove 로 경고 뒤 전환」 — 예전엔 모든 패치가
             「TetGenRemesher not built」 로 실패하고 산출은 입력 그대로였다). 넣은 빌드는 경고 없이 TetGen 이 패치를 받는다. 어느 빌드인지는
             도구의 말과 따로 바이너리에 TetGen 만 가진 글(「Delaunizing vertices」)이 있나로 가린다.
  P-3 ~ P-8  TetGen 을 넣은 빌드에서만(안 넣은 빌드는 SKIP 으로 찍는다).
    P-3 · P-4  흔든 Kuhn 상자(안쪽 절점만)를 두 고리로 — rc 0 · 부피 그대로 · 뒤집힌 사면체 0 · 셋 넘게 쓰인 면 0.
    P-5        파트가 바둑판인 상자 — 꼭짓점 고리 패치가 모서리로 꼬집혀 다양체 고침이 돈다(「repaired 1, left 0」) · 패치 성공.
    P-6        틈 난 덱(옛 generate 나눔 — 칸마다 같은 다섯 사면체, 이 시험이 짓는다)을 꼭짓점 고리 · tetgen 으로 — rc 0(예전 SIGABRT) ·
               TetGen 이 자기 교차로 실패한 패치가 있다(그 길을 지났다) · tetgen-tmpfile_skipped.* 없음.
    P-7        안쪽 절점 하나를 패치 밖으로 민 상자 — TetGen 이 그 점을 안 쓴다. 스위치 J 없이는 뒤집힌 사면체 6(번호가 밀렸다).
    P-8        tetgen.min_dihedral_deg 를 TetGen 에 넘긴다(-q<비>/<각> · 2026-12-04 δ7b — 예전엔 읽기만 하고 넘기지 않아 0 과 18 의 산출이
               같았다). 흔든 Kuhn 6³ · node 고리 — 18 이 0 보다 최소 이면각 10° 밑 사면체가 적다 · 기본값은 /10.00.
    P-9 ~ P-11 TetGen 산출은 패치 쪽만 끼운다(2026-12-05 · δ8b · 사용자 결정 「고친다」 · H1 (가)). TetGen 은 패치 겉면 삼각형만 받아 그
               삼각형들이 두른 곳을 모두 채운다 — 패치가 덮지 않은 곳까지 채운 사면체가 밖의 요소와 겹쳐 rc 0 으로 나갔다. 이제 겉면의 원래
               감김으로 패치 쪽 영역만 남기고, 끼우기 전에 패치마다 ① 부호 부피 합 ② 셋 넘게 쓰인 면 ③ 패치 겉면 ④ 패치 밖 솔리드와 겹친
               새 면을 재서 어긋나면 그 패치를 실패로 돌린다(fallback 이 있으면 그쪽이 받는다). 잰 값은 `stats`(test_tetremesh_localimprove).
    P-9        개재물 — 흔들지 않은 Kuhn 6³ 가운데 2×2×2 칸이 다른 파트(PID 2) · target_pids [1] · min_jacobian 0.95(PID 1 이 한 패치).
               예전엔 TetGen 이 개재물 자리까지 채워 사면체 1296 → 1339 · 부피 216 → 224 · 셋 넘게 쓰인 면 84(rc 0 · 건강한 덱).
    P-10       안쪽만 흔든 Kuhn 6³(L-1 의 덱) 두 고리 — 부피 · 겉면 그대로 · 셋 넘게 쓰인 면 0(예전 face 고리 216 → 217.03 · 16).
    P-11       겉면까지 흔든 tetramesh(L-3 의 덱 · 엉킨 덱) 두 고리 — fallback 없이도 부피 · 겉면 그대로 · 셋 넘게 쓰인 면 0(예전 node 4 ·
               face 28 · 부피 +0.054 · 겉면 −4). TetGen 이 원리로 못 채우는 패치(뒤집힌 사면체뿐 — 「nothing lies on the patch side」 · 새 안쪽
               면이 패치 밖 사면체의 면과 같다 — 「faces shared with solids outside the patch」)는 실패한 패치로 남고 글에 잰 값(부호 부피 앞
               → 뒤 · 셋 넘게 쓰인 면 · 겉면 · 밖과 나눠 쓰는 새 면)을 싣는다. `fallback: localimprove` 를 걸면 실패한 패치 0.
    P-12       TetGen 이 죽는 덱(2026-12-05 · δ8b K4) — 스스로 엇갈린 강체 공 메시(5×5×5 격자를 공 꼴로 옮기고 칸마다 같은 방향 다섯
               사면체 · /data tet10_elform_study 의 덱과 같은 꼴) · node 고리 · tetgen. TetGen 1.6.0 이 그 패치에서 SIGSEGV 로 죽어 실행째
               rc 139(산출 · 글 없음)였다. 이제 TetGen 을 패치마다 자식 프로세스에서 돌려 죽은 패치만 실패로 센다 — rc 0 · 「crashed in its own
               process (signal 11」 · 부피 · 겉면 그대로 · 작업 폴더에 core 없음 · fallback 이 그 패치를 받는다. 메모리 상한(prlimit --as
               4 GiB) · 시간 상한(300 초) 아래에서 돈다.

usage: test_tetremesh_patches.py <KooRemapper 바이너리>
"""
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import test_tetremesh_localimprove as LI  # noqa: E402 — 재는 뜻의 정본 stats · L-1 · L-3 의 덱

FAILS, OKS, SKIPS = [], [], []
FACES = ((1, 2, 3), (0, 3, 2), (0, 1, 3), (0, 2, 1))
EQ = 0.11785113019775793


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def skip(name, why):
    SKIPS.append(name)
    print("  %-96s SKIP (%s)" % (name, why))


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], cwd=cwd, capture_output=True, text=True, timeout=600,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


# ── 덱 짓기 · 읽기 ─────────────────────────────────────────────────────────────────────────────────────
def kuhn_box(path, n, jiggle=0.0, seed=1, checker=False):
    """n×n×n 칸을 칸마다 사면체 여섯(Kuhn — 이웃 칸과 면이 맞는다)으로. jiggle>0 이면 안쪽 절점만 가까운 모서리의 그 몫까지 흔든다."""
    def nid(i, j, k):
        return 1 + i + (n + 1) * (j + (n + 1) * k)
    P = {}
    for k in range(n + 1):
        for j in range(n + 1):
            for i in range(n + 1):
                P[nid(i, j, k)] = [float(i), float(j), float(k)]
    if jiggle:
        rnd = random.Random(seed)
        for k in range(1, n):
            for j in range(1, n):
                for i in range(1, n):
                    if rnd.random() < 0.6:
                        P[nid(i, j, k)] = [c + rnd.uniform(-jiggle, jiggle) for c in P[nid(i, j, k)]]
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.9e%16.9e%16.9e" % (q, *P[q]) for q in sorted(P)] + ["*ELEMENT_SOLID"]
    e = 0
    for k in range(n):
        for j in range(n):
            for i in range(n):
                pid = 1 + ((i + j + k) % 2 if checker else 0)
                for a, b in ((1, 2), (2, 1), (1, 3), (3, 1), (2, 3), (3, 2)):
                    p, seq = [0, 0, 0], [nid(i, j, k)]
                    for ax in (a, b, 6 - a - b):
                        p[ax - 1] += 1
                        seq.append(nid(i + p[0], j + p[1], k + p[2]))
                    n0, n1, n2, n3 = seq
                    if (a, b) in ((2, 1), (1, 3), (3, 2)):
                        n1, n2 = n2, n1
                    e += 1
                    L.append("%8d%8d%8d%8d%8d%8d%8d%8d%8d%8d" % (e, pid, n0, n1, n2, n3, n3, n3, n3, n3))
    for pid in ((1, 2) if checker else (1,)):
        L += ["*PART", "p%d" % pid, "%10d%10d%10d" % (pid, 1, 1)]
    L += ["*SECTION_SOLID", "%10d%10d" % (1, 10), "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.8E-09", "2.1E+05", "0.3"), "*END"]
    open(path, "w").write("\n".join(L) + "\n")


def read_tets(path):
    nodes, tets, kw, pending = {}, [], None, None
    for s in open(path, encoding="utf-8", errors="replace").read().split("\n"):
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
                ids, pending = t, None
            elif len(t) == 2:
                pending = t
                continue
            else:
                ids = t[2:]
            u = []
            for v in ids:
                if v and v not in u:
                    u.append(v)
            if len(u) == 4:
                tets.append(tuple(u))
    return nodes, tets


def tet_stats(path):
    """(부피 합, 뒤집힌 수, 셋 넘는 사면체가 나눠 쓴 면 수)"""
    P, tets = read_tets(path)
    vol, inv, face = 0.0, 0, {}
    for t in tets:
        p = [P[q] for q in t]
        e1, e2, e3 = ([p[m][i] - p[0][i] for i in range(3)] for m in (1, 2, 3))
        V = (e1[0] * (e2[1] * e3[2] - e2[2] * e3[1]) + e1[1] * (e2[2] * e3[0] - e2[0] * e3[2])
             + e1[2] * (e2[0] * e3[1] - e2[1] * e3[0])) / 6.0
        vol += V
        inv += V <= 0
        for f in FACES:
            k = tuple(sorted(t[x] for x in f))
            face[k] = face.get(k, 0) + 1
    return vol, inv, sum(1 for c in face.values() if c > 2)


def low_dihedral(path, bound=10.0):
    """최소 이면각이 bound(도) 밑인 사면체 수."""
    P, tets = read_tets(path)
    n = 0
    for t in tets:
        p = [P[q] for q in t]
        tmin = 180.0
        for i, j, k, l in ((0, 1, 2, 3), (0, 2, 1, 3), (0, 3, 1, 2), (1, 2, 0, 3), (1, 3, 0, 2), (2, 3, 0, 1)):
            e = [p[j][x] - p[i][x] for x in range(3)]
            a = [p[k][x] - p[i][x] for x in range(3)]
            b = [p[l][x] - p[i][x] for x in range(3)]
            u = (e[1] * a[2] - e[2] * a[1], e[2] * a[0] - e[0] * a[2], e[0] * a[1] - e[1] * a[0])
            v = (e[1] * b[2] - e[2] * b[1], e[2] * b[0] - e[0] * b[2], e[0] * b[1] - e[1] * b[0])
            nu, nv = sum(c * c for c in u) ** 0.5, sum(c * c for c in v) ** 0.5
            c = sum(u[x] * v[x] for x in range(3)) / (nu * nv) if nu > 0 and nv > 0 else 1.0
            tmin = min(tmin, math.degrees(math.acos(max(-1.0, min(1.0, c)))))
        n += tmin < bound
    return n


def cfg(d, name, model, backend, mode, extra=""):
    open(os.path.join(d, name), "w").write(
        "model: %s\noutput: %s.k\nbackend: %s\nring_mode: %s\n%s" % (model, name[:-5], backend, mode, extra))
    return name


def cracked_deck(path, nx, ny, nz, h=(5.0, 7.0, 0.5)):
    """옛 generate 나눔(칸마다 같은 다섯 사면체 — 모서리 0 · 2 · 5 · 7 + 가운데 1-3-4-6)의 틈 난 덱 — 이웃 칸이 맞닿은 사각 면을 다른 대각선으로
    나눈다(2026-12-04 전 저장소 wd_flat_tet.k 와 같은 꼴)."""
    def nid(i, j, k):
        return 1 + i + (nx + 1) * (j + (ny + 1) * k)
    L = ["*KEYWORD", "*NODE"]
    for k in range(nz + 1):
        for j in range(ny + 1):
            for i in range(nx + 1):
                L.append("%8d%16.9e%16.9e%16.9e" % (nid(i, j, k), i * h[0], j * h[1], k * h[2]))
    L.append("*ELEMENT_SOLID")
    e = 0
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                n = [nid(i, j, k), nid(i + 1, j, k), nid(i + 1, j + 1, k), nid(i, j + 1, k),
                     nid(i, j, k + 1), nid(i + 1, j, k + 1), nid(i + 1, j + 1, k + 1), nid(i, j + 1, k + 1)]
                for t in ((0, 1, 3, 4), (1, 2, 3, 6), (1, 4, 5, 6), (3, 4, 6, 7), (1, 3, 4, 6)):
                    e += 1
                    q = [n[x] for x in t]
                    L.append("%8d%8d" % (e, 1) + "".join("%8d" % v for v in q + [q[3]] * 4))
    L += ["*PART", "p", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 10), "*END"]
    open(path, "w").write("\n".join(L) + "\n")


def cavity_deck(path, n=6):
    """흔들지 않은 Kuhn n³ 의 가운데 2×2×2 칸(칸 번호 2 · 3)을 다른 파트(PID 2 — 개재물)로. 나머지는 PID 1(δ8b K1 의 재현 덱)."""
    kuhn_box(path, n)
    out, kw = [], None
    for s in open(path).read().split("\n"):
        if s.startswith("*"):
            kw = s.strip()
            if kw == "*PART":
                out += ["*PART", "core", "%10d%10d%10d" % (2, 1, 1)]
        elif kw == "*ELEMENT_SOLID" and s.strip():
            c = (int(s[:8]) - 1) // 6
            if all(2 <= v <= 3 for v in (c % n, (c // n) % n, c // (n * n))):
                s = s[:8] + "%8d" % 2 + s[16:]
        out.append(s)
    open(path, "w").write("\n".join(out))


def ball_deck(path, n=4, c=(30.0, 30.0, 14.1)):
    """스스로 엇갈린 강체 공 — (n+1)³ 격자 p ∈ [−1,1]³ 을 c + p·2(2 − |p|) 로 옮기고(꼭짓점이 안으로 접힌다) 칸마다 같은 방향 다섯 사면체
    (이웃 칸과 면이 안 맞는다). /data/tet10_elform_study/ex07 의 공 메시와 요소 줄 · 좌표가 같은 꼴(δ8b K4 의 재현)."""
    m = n + 1

    def nid(i, j, k):
        return 10001 + i + m * j + m * m * k
    L = ["*KEYWORD", "*NODE"]
    for k in range(m):
        for j in range(m):
            for i in range(m):
                p = (-1 + 2.0 * i / n, -1 + 2.0 * j / n, -1 + 2.0 * k / n)
                f = 2.0 * (2.0 - math.sqrt(sum(x * x for x in p)))
                L.append("%8d%16.6f%16.6f%16.6f" % (nid(i, j, k), c[0] + p[0] * f, c[1] + p[1] * f, c[2] + p[2] * f))
    L.append("*ELEMENT_SOLID")
    e = 20001
    for k in range(n):
        for j in range(n):
            for i in range(n):
                def a(di, dj, dk):
                    return nid(i + di, j + dj, k + dk)
                for t in ((a(0, 0, 0), a(1, 0, 0), a(0, 1, 0), a(0, 0, 1)), (a(1, 0, 0), a(1, 1, 0), a(0, 1, 0), a(1, 1, 1)),
                          (a(0, 1, 0), a(0, 0, 1), a(1, 1, 1), a(0, 1, 1)), (a(1, 0, 0), a(0, 0, 1), a(1, 0, 1), a(1, 1, 1)),
                          (a(1, 0, 0), a(0, 1, 0), a(0, 0, 1), a(1, 1, 1))):
                    L.append("%8d%8d" % (e, 3) + "".join("%8d" % x for x in (t[0], t[1], t[2], t[3], t[3], t[3], t[3], t[3])))
                    e += 1
    L.append("*END")
    open(path, "w").write("\n".join(L) + "\n")


def allow_core():
    """코어 덤프 소프트 상한을 하드 상한까지 올린다 — 자식이 덤프를 남기지 않는지(코어 없음)를 덤프가 나는 환경에서 재게."""
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (resource.getrlimit(resource.RLIMIT_CORE)[1],) * 2)
    except (ImportError, ValueError, OSError):
        pass


def run_limited(binary, cwd, *args):
    """메모리 상한(prlimit --as 4 GiB — 있으면) · 시간 상한 300 초 아래에서 돌린다. 시간을 넘기면 rc 'TIMEOUT'."""
    pre = ["prlimit", "--as=4294967296"] if shutil.which("prlimit") else []
    try:
        p = subprocess.run(pre + [binary, *args], cwd=cwd, capture_output=True, text=True, timeout=300,
                           encoding="utf-8", errors="replace", preexec_fn=allow_core)
    except subprocess.TimeoutExpired:
        return "TIMEOUT", ""
    return p.returncode, p.stdout + p.stderr


def same_mesh(tag, a, b, rc, out):
    """부호 부피 · 패치 겉면(한 번 쓰인 면) 그대로 · 셋 넘게 쓰인 면 0 — a 입력 · b 산출의 LI.stats."""
    if not check("%s — rc 0 · 산출" % tag, rc == 0 and b is not None, out[-400:]):
        return False
    return check("%s — 부피 %.9g → %.9g · 셋 넘게 쓰인 면 %d · 겉면 +%d −%d"
                 % (tag, a["vol"], b["vol"], b["over"], len(b["skin"] - a["skin"]), len(a["skin"] - b["skin"])),
                 abs(b["vol"] - a["vol"]) <= 1e-7 * abs(a["vol"]) and b["over"] == 0 and b["skin"] == a["skin"], out[-600:])


def has_tetgen(binary):
    """이 빌드에 TetGen 이 들었나 — TetGen 만 가진 글이 바이너리에 있나(도구가 하는 말과 따로 본다)."""
    with open(binary, "rb") as f:
        return b"Delaunizing vertices" in f.read()


def deck_body(path):
    """$ Date 줄을 뺀 덱 글(산출 비교용 — 머리의 날짜만 실행마다 다르다)."""
    if not os.path.exists(path):
        return None
    return [l for l in open(path, encoding="utf-8", errors="replace").read().split("\n") if not l.startswith("$ Date")]


def histogram_total(out):
    m = re.search(r"quality histogram across (\d+) TETs", out)
    return int(m.group(1)) if m else -1


def removed(out):
    m = re.search(r"Elements removed:\s+(\d+)", out)
    return int(m.group(1)) if m else -1


def unchanged(out):
    m = re.search(r"Elements unchanged:\s+(\d+)", out)
    return int(m.group(1)) if m else -1


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="tetremesh_patches_")
    try:
        kuhn_box(os.path.join(d, "jig.k"), 5, jiggle=0.4, seed=2)
        vol0, inv0, _ = tet_stats(os.path.join(d, "jig.k"))
        print("P-1 · P-2  패치는 서로 겹치지 않는다 — report_only 의 패치 안 사면체 수 = 지운 요소 수 + 그대로 남긴 요소 수(localimprove)")
        for mode in ("face", "node"):
            rc, rep = run(binary, d, "tetremesh", cfg(d, "r_%s.yaml" % mode, "jig.k", "localimprove", mode, "report_only: true\n"))
            rc2, out = run(binary, d, "tetremesh", cfg(d, "l_%s.yaml" % mode, "jig.k", "localimprove", mode))
            n, r, u = histogram_total(rep), removed(out), unchanged(out)
            check("%s 고리 — 패치 안 사면체 %d = 지운 요소 %d + 그대로 %d (rc %d · %d)" % (mode, n, r, u, rc, rc2),
                  rc == 0 and rc2 == 0 and n > 0 and r >= 0 and u >= 0 and n == r + u, rep[-300:] + out[-300:])

        tg = has_tetgen(binary)
        warn = "이 빌드에는 TetGen 이 없다 — localimprove 로 돈다"
        print("T-1  backend: tetgen — 이 빌드에 TetGen 이 %s(바이너리의 「Delaunizing vertices」)" % ("있다" if tg else "없다"))
        rc, probe = run(binary, d, "tetremesh", cfg(d, "probe.yaml", "jig.k", "tetgen", "face", "report_only: false\n"))
        if not tg:
            rc2, li = run(binary, d, "tetremesh", cfg(d, "probe_li.yaml", "jig.k", "localimprove", "face"))
            check("TetGen 없는 빌드 — rc 0 · 경고 한 줄 · 「TetGenRemesher not built」 없음 · LocalImprove 가 패치를 받았다",
                  rc == 0 and probe.count(warn) == 1 and "not built" not in probe and "[patch ok] LocalImprove" in probe
                  and "[patch fail]" not in probe, probe[-500:])
            a, b = deck_body(os.path.join(d, "probe.k")), deck_body(os.path.join(d, "probe_li.k"))
            check("TetGen 없는 빌드 — 산출이 backend: localimprove 와 같다($ Date 줄 빼고 · %s 줄)" % (len(a) if a else "-"),
                  rc2 == 0 and a is not None and a == b, li[-300:])
            for name in ("P-3", "P-4", "P-5", "P-6", "P-7", "P-8", "P-9", "P-10", "P-11", "P-12"):
                skip(name, "이 빌드는 TetGen 을 넣지 않았다(KOOREMAPPER_BUILD_TETGEN=OFF)")
        else:
            check("TetGen 든 빌드 — rc 0 · 경고 없음 · TetGen 이 패치를 받았다",
                  rc == 0 and warn not in probe and "[patch ok] TetGen" in probe, probe[-500:])
            print("P-3 · P-4  흔든 Kuhn 상자(부피 %.6g · 뒤집힌 사면체 %d) — tetgen 두 고리" % (vol0, inv0))
            for mode in ("face", "node"):
                rc, out = run(binary, d, "tetremesh", cfg(d, "t_%s.yaml" % mode, "jig.k", "tetgen", mode))
                ok = rc == 0 and os.path.exists(os.path.join(d, "t_%s.k" % mode))
                vol, inv, over = tet_stats(os.path.join(d, "t_%s.k" % mode)) if ok else (0, -1, -1)
                check("%s 고리 — rc 0 · 부피 %.6g(입력 %.6g) · 뒤집힌 %d · 셋 넘게 쓰인 면 %d" % (mode, vol, vol0, inv, over),
                      ok and abs(vol - vol0) < 1e-6 * vol0 and inv == 0 and over == 0, out[-600:])
                check("%s 고리 — TetGen 이 점을 버려 번호가 밀린 패치가 없다(「new nodes=-」 없음)" % mode,
                      "new nodes=-" not in out, out[-400:])

            print("P-7  안쪽 절점 하나를 패치 경계 밖으로 민 상자 — TetGen 이 그 점을 안 쓴다(예전엔 버리며 번호를 다시 매겼다)")
            kuhn_box(os.path.join(d, "push.k"), 4)
            L = open(os.path.join(d, "push.k")).read().split("\n")
            mid = 1 + 2 + 5 * (2 + 5 * 2)   # (2, 2, 2)
            at = L.index("*NODE") + mid   # 절점 줄은 번호 차례(1 부터)
            L[at] = "%8d%16.9e%16.9e%16.9e" % (mid, 2.0, 2.0, 3.8)
            open(os.path.join(d, "push.k"), "w").write("\n".join(L))
            pv0, pinv0, _ = tet_stats(os.path.join(d, "push.k"))
            for mode in ("face", "node"):
                rc, out = run(binary, d, "tetremesh", cfg(d, "p_%s.yaml" % mode, "push.k", "tetgen", mode, "patch:\n  ring_expand: 2\n"))
                vol, inv, over = tet_stats(os.path.join(d, "p_%s.k" % mode)) if rc == 0 else (0, -1, -1)
                check("%s 고리 — rc 0 · 부피 %.6g(입력 %.6g) · 뒤집힌 %d(입력 %d · J 없던 face 는 6) · 셋 넘게 쓰인 면 %d"
                      % (mode, vol, pv0, inv, pinv0, over),
                      rc == 0 and abs(vol - pv0) < 1e-6 * pv0 and inv == 0 and over == 0, out[-600:])

            print("P-5  파트가 바둑판인 상자 — 꼭짓점 고리 패치가 모서리로 꼬집힌다")
            kuhn_box(os.path.join(d, "checker.k"), 6, checker=True)
            rc, out = run(binary, d, "tetremesh", cfg(d, "c.yaml", "checker.k", "tetgen", "node",
                                                      "selection:\n  mode: explicit_ids\n  element_ids: [640, 650]\n  ring_expand: 2\n"))
            check("다양체 고침이 돈다 — 「repaired 2, left 0」 · 패치 둘 다 성공 · rc 0",
                  rc == 0 and "repaired 2, left 0" in out and "Patches succeeded:       2" in out, out[-600:])
            vol, inv, over = tet_stats(os.path.join(d, "c.k")) if rc == 0 else (0, -1, -1)
            check("바둑판 상자 — 부피 216 그대로 · 셋 넘게 쓰인 면 0", abs(vol - 216.0) < 1e-6 and over == 0, (vol, inv, over))

            print("P-6  틈 난 덱(옛 generate 나눔 — 칸마다 같은 다섯 사면체)을 꼭짓점 고리 · tetgen 으로")
            cracked_deck(os.path.join(d, "wd.k"), 20, 5, 2)
            for mode in ("node", "face"):
                rc, out = run(binary, d, "tetremesh", cfg(d, "w_%s.yaml" % mode, "wd.k", "tetgen", mode,
                                                          "selection:\n  mode: explicit_ids\n  element_ids: [100, 300, 500, 700, 900]\n"))
                check("%s 고리 — rc 0(예전 꼭짓점 고리는 SIGABRT 134 — TetGen 실패 길의 힙 넘침)" % mode, rc == 0, "rc=%d %s" % (rc, out[-400:]))
                if mode == "node":
                    check("node 고리 — TetGen 이 자기 교차로 실패한 패치가 있다(code=3 — 그 길을 지났다)", "code=3" in out, out[-400:])
            stray = [f for f in os.listdir(d) if "skipped" in f]
            check("작업 폴더에 tetgen-tmpfile_skipped.* 가 없다(실패 길이 쓰던 곁 파일)", not stray, stray)

            print("P-8  tetgen.min_dihedral_deg 를 TetGen 에 넘긴다(-q<비>/<각>)")
            kuhn_box(os.path.join(d, "dih.k"), 6, jiggle=0.35, seed=3)
            low, logs = {}, {}
            for deg in ("0", "18", None):
                name = "dih_%s.yaml" % (deg or "default")
                rc, logs[deg] = run(binary, d, "tetremesh", cfg(d, name, "dih.k", "tetgen", "node",
                                                               "tetgen:\n  min_dihedral_deg: %s\n" % deg if deg else ""))
                low[deg] = low_dihedral(os.path.join(d, name[:-5] + ".k")) if rc == 0 else -1
            check("0 · 18 · 기본 — 스위치에 /0.00 · /18.00 · /10.00",
                  "/0.00YBQFJ" in logs["0"] and "/18.00YBQFJ" in logs["18"] and "/10.00YBQFJ" in logs[None],
                  logs["18"][-300:])
            check("18 이 0 보다 최소 이면각 10° 밑 사면체가 적다(%d < %d) — 값이 산출에 닿는다" % (low["18"], low["0"]),
                  0 <= low["18"] < low["0"])

            print("P-9  개재물(가운데 2×2×2 칸이 다른 파트) — TetGen 이 패치가 감싼 자리를 채우지 않는다")
            cavity_deck(os.path.join(d, "cav.k"), 6)
            a = LI.stats(os.path.join(d, "cav.k"))
            rc, out = run(binary, d, "tetremesh", cfg(d, "cav_t.yaml", "cav.k", "tetgen", "node",
                                                      "target_pids: [1]\nquality:\n  min_jacobian: 0.95\n"))
            b = LI.stats(os.path.join(d, "cav_t.k")) if rc == 0 and os.path.exists(os.path.join(d, "cav_t.k")) else None
            if same_mesh("개재물 · node 고리", a, b, rc, out):
                check("개재물 — 사면체 %d → %d(예전 1339 · 부피 224 · 셋 넘게 쓰인 면 84) · 「dropped N tets across the patch boundary」"
                      % (a["n"], b["n"]), b["n"] == a["n"] and re.search(r"dropped \d+ tets across the patch boundary", out), out[-600:])

            print("P-10  안쪽만 흔든 Kuhn 6³(L-1 의 덱) — 두 고리 · fallback 없음")
            LI.kuhn_box(os.path.join(d, "k666.k"), 6, 0.45, 5)
            a = LI.stats(os.path.join(d, "k666.k"))
            for mode in ("face", "node"):
                rc, out = run(binary, d, "tetremesh", cfg(d, "k666_%s.yaml" % mode, "k666.k", "tetgen", mode))
                outk = os.path.join(d, "k666_%s.k" % mode)
                same_mesh("%s 고리(예전 face 216 → 217.03 · 셋 넘게 쓰인 면 16)" % mode, a,
                          LI.stats(outk) if rc == 0 and os.path.exists(outk) else None, rc, out)

            print("P-11  겉면까지 흔든 tetramesh(L-3 의 덱 · 엉킨 덱) — 원리로 못 채우는 패치는 실패한 패치로 · fallback 이 받는다")
            LI.jiggle_deck(os.path.join(REPO, "examples", "mesh", "tetramesh.k"), os.path.join(d, "tm.k"), 0.5, 0.8, 1)
            a = LI.stats(os.path.join(d, "tm.k"))
            kinds = {}
            for mode in ("node", "face"):
                rc, out = run(binary, d, "tetremesh", cfg(d, "tm_%s.yaml" % mode, "tm.k", "tetgen", mode))
                outk = os.path.join(d, "tm_%s.k" % mode)
                same_mesh("%s 고리 · fallback 없음(예전 셋 넘게 쓰인 면 node 4 · face 28)" % mode, a,
                          LI.stats(outk) if rc == 0 and os.path.exists(outk) else None, rc, out)
                for line in re.findall(r"\[patch fail\][^\n]*", out):
                    if "faces shared with solids outside the patch" in line and "does not fill the patch" in line:
                        m = re.search(r"faces shared with solids outside the patch (\d+)", line)
                        if m and int(m.group(1)) > 0:
                            kinds.setdefault("outside", []).append(line)
                    if "nothing lies on the patch side" in line:
                        kinds.setdefault("nothing", []).append(line)
            for k, what in (("outside", "새 안쪽 면이 패치 밖 사면체의 면과 같다(「faces shared with solids outside the patch N」)"),
                            ("nothing", "뒤집힌 사면체뿐(「nothing lies on the patch side」)")):
                lines = kinds.get(k, [])
                check("실패한 패치 — %s %d · 글에 잰 값(「signed volume … -> …」 · 셋 넘게 쓰인 면 · 겉면)" % (what, len(lines)),
                      lines and all("signed volume" in l and "faces used by more than two tets" in l and "patch skin +" in l for l in lines),
                      "\n".join(lines[:2]))
            for mode in ("node", "face"):
                rc, out = run(binary, d, "tetremesh", cfg(d, "tmfb_%s.yaml" % mode, "tm.k", "tetgen", mode, "fallback: localimprove\n"))
                outk = os.path.join(d, "tmfb_%s.k" % mode)
                if same_mesh("%s 고리 · fallback: localimprove" % mode, a, LI.stats(outk) if rc == 0 and os.path.exists(outk) else None, rc, out):
                    check("%s 고리 · fallback — 실패한 패치 0 · fallback 이 받은 패치 %d" % (mode, out.count("[patch fallback]")),
                          "Patches failed" not in out and "[patch fail]" not in out and out.count("[patch fallback]") > 0, out[-400:])

            print("P-12  TetGen 이 죽는 덱(스스로 엇갈린 강체 공) — 죽은 패치만 실패로(자식 프로세스) · 메모리 4 GiB · 300 초 상한 아래")
            kd = os.path.join(d, "k4")
            os.makedirs(kd)
            ball_deck(os.path.join(kd, "ball.k"))
            a = LI.stats(os.path.join(kd, "ball.k"))
            rc, out = run_limited(binary, kd, "tetremesh", cfg(kd, "ball_t.yaml", "ball.k", "tetgen", "node"))
            outk = os.path.join(kd, "ball_t.k")
            if same_mesh("공 · node 고리(예전 rc 139 — 산출 · 글 없음)", a, LI.stats(outk) if rc == 0 and os.path.exists(outk) else None,
                         rc, out):
                check("공 — 죽은 패치는 실패한 패치로 센다(「crashed in its own process (signal 11」)",
                      re.search(r"\[patch fail\][^\n]*crashed in its own process \(signal 11", out) is not None, out[-600:])
            check("공 — 작업 폴더에 core 가 없다(자식은 코어 덤프를 남기지 않는다 — 코어 상한을 올려 돌렸다)",
                  not [f for f in os.listdir(kd) if f == "core" or f.startswith("core.")], os.listdir(kd))
            rc, out = run_limited(binary, kd, "tetremesh", cfg(kd, "ball_fb.yaml", "ball.k", "tetgen", "node", "fallback: localimprove\n"))
            outk = os.path.join(kd, "ball_fb.k")
            if same_mesh("공 · node 고리 · fallback: localimprove", a, LI.stats(outk) if rc == 0 and os.path.exists(outk) else None, rc, out):
                check("공 · fallback — 죽은 패치를 fallback 이 받는다 · 실패한 패치 0",
                      re.search(r"\[patch fallback\] TetGen failed \(TetGen: tetrahedralize\(\) crashed", out) is not None
                      and "[patch fail]" not in out, out[-600:])
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL %d  (OK %d · SKIP %d)" % (len(FAILS), len(OKS), len(SKIPS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항%s" % (len(OKS), " · SKIP %d" % len(SKIPS) if SKIPS else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
