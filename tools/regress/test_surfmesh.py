#!/usr/bin/env python3
# surfmesh 의 파트별 경계면 · 바이너리 형식 · JSON 요지를 작은 덱으로 닫힌식과 맞춘다 — 3D 뷰어가 이 꼴을 그대로 읽는다
"""`surfmesh` 의 계약 (2026-12-02 · group-view-1202 계획 B).

왜 이 시험이 있나.

  `surfmesh` 의 산출은 다른 사람이 짜는 백엔드 API 와 브라우저 뷰어가 **바이트 그대로** 읽는다. 형식이 한 칸 어긋나면 뷰어는
  그럴듯한 엉뚱한 모양을 그린다. 그리고 면을 세는 규칙이 surfview(전체 자유면)와 다르다 — **파트 안에서** 한 번만 나오는 면을
  낸다. 같은 파트의 두 요소가 나눈 면은 빠지고, 두 파트 사이 면은 파트마다 하나씩 남아 단면에서 층 경계가 보인다.

  이 시험은 그 규칙을 닫힌식으로 못 박고(.bin 을 struct 로 풀어 잰다), JSON 이 .bin 과 맞는지 본다.
    · HEX8 하나 → 면 6 · 삼각형 12 (감김은 바깥)
    · 면을 나눈 HEX8 둘(같은 파트) → 면 10 · 삼각형 20
    · 같은 둘(다른 파트) → 면 12 · 삼각형 24 · interfaces 2
    · TET4 하나 → 삼각형 4 · PENTA6 → 8 · 셸 사각 → 2 · 셸 삼각 → 1 · 같은 셸 둘 → 2
    · 마스터 덱(기하가 *INCLUDE 안) · 믿을 수 없는 2차 파트는 빼고 rc 0 · 코너를 아는 2차는 코너로
    · 요소 없음 · max_triangles 넘음 · 남은 파트 없음 → rc 1 · 파일 없음
    · 절점 · 요소 번호가 덱 번호 · 파트 구간이 이어 붙는다 · JSON 수 · bbox 가 .bin 과 같다
    · outer_only — 덱 전체의 바깥 면(다른 파트 HEX8 둘 → 10면 · 20 · 파트마다 10) · 셸이 덮은 솔리드 면은 바깥이 아니고 셸은 낸다
      (surfview 는 둘 다 지워 구멍이 난다 — 10) · 파트를 건넌 같은 셸은 하나
    · pids — 파트별 갈래는 고른 파트만 센다 · 바깥 갈래는 덱 전체로 가린 뒤 고른 파트만 · 없는 번호는 pids_missing · 다 없으면 rc 1 ·
      max_triangles 는 고른 뒤의 수에 · 꼴(흐름 · 목록 · 한 값 · null)과 잘못된 값
    · 리뷰(12-02) — 리더가 읽지 않는 요소 카드는 skipped.unread_elements · 그것만 있는 덱의 까닭(2026-12-04 · D17 부터 옵션 변형 _ORTHO ·
      _H20 · COMPOSITE · TSHELL_BETA 는 리더가 읽어 그린다 — 남은 것은 COMPOSITE 를 다른 옵션과 쌓은 꼴 따위) ·
      감김을 부호 있는 부피로(TET4 · PENTA6 · 육면체 꼴 쐐기) · 찌그러진 면 셈 · 빠진 절점 뒤 파트 구간 · 삼각 셸의 빈 N4 · 찌그러진
      사각 셸 · 바깥+pids 의 셸 덮개 · 쓰다 멈추면 앞선 짝까지 지운다(거절이면 그대로) · 유한하지 않은 좌표 · 겹친 pids 키

usage: test_surfmesh.py <KooRemapper 바이너리>
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

FAILS = []
OKS = []


def check(name, cond, detail=""):
    print("  %-70s %s" % (name, "OK" if cond else "FAIL"))
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    return cond


def run(binary, cwd, cfg):
    p = subprocess.run([binary, "surfmesh", cfg], capture_output=True, text=True, timeout=600, cwd=cwd,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def write_cfg(path, **kw):
    write(path, "".join("%s: %s\n" % (k, v) for k, v in kw.items()))


CUBE = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
TWO = CUBE + [(0, 0, 2), (1, 0, 2), (1, 1, 2), (0, 1, 2)]


def deck(nodes, solids=(), shells=(), tshells=(), parts=None, extra=(), nid0=1, keyword=True):
    """덱 글. nodes = [(x,y,z)] — 번호는 nid0 부터. solids/shells/tshells = [(eid, pid, [절점 번호])].
    parts = {pid: (제목, 'solid'|'shell', elform)} — 없으면 요소의 pid 마다 솔리드 ELFORM 1(셸이면 셸)."""
    L = ["*KEYWORD"] if keyword else []
    if nodes:
        L.append("*NODE")
        for i, (x, y, z) in enumerate(nodes, start=nid0):
            L.append("%8d%16.9f%16.9f%16.9f" % (i, x, y, z))
    for kw, els in (("*ELEMENT_SOLID", solids), ("*ELEMENT_TSHELL", tshells), ("*ELEMENT_SHELL", shells)):
        if els:
            L.append(kw)
            for e, p, c in els:
                L.append("%8d%8d" % (e, p) + "".join("%8d" % v for v in c))
    if parts is None:
        parts = {}
        for e, p, c in list(solids) + list(tshells):
            parts.setdefault(p, ("p%d" % p, "solid", 1))
        for e, p, c in shells:
            parts.setdefault(p, ("p%d" % p, "shell", 16))
    for pid, (title, kind, ef) in sorted(parts.items()):
        L += ["*PART", title, "%10d%10d%10d" % (pid, pid, 1)]
        if kind == "shell":
            L += ["*SECTION_SHELL", "%10d%10d" % (pid, ef), "%10.6g%10.6g%10.6g%10.6g" % (0.05, 0.05, 0.05, 0.05)]
        else:
            L += ["*SECTION_SOLID", "%10d%10d" % (pid, ef)]
    if parts:
        L += ["*MAT_ELASTIC", "%10d%10.4g%10.6g%10.4g" % (1, 7.85e-9, 210000.0, 0.3)]
    L += list(extra)
    L.append("*END")
    return "\n".join(L) + "\n"


def read_bin(path):
    b = open(path, "rb").read()
    out = {"size": len(b), "magic": b[:4]}
    ver, V, T, P = struct.unpack_from("<4I", b, 4)
    out.update(ver=ver, V=V, T=T, P=P)
    off = 20
    out["pos"] = struct.unpack_from("<%df" % (3 * V), b, off); off += 12 * V
    out["nids"] = struct.unpack_from("<%dI" % V, b, off); off += 4 * V
    out["idx"] = struct.unpack_from("<%dI" % (3 * T), b, off); off += 12 * T
    out["eids"] = struct.unpack_from("<%dI" % T, b, off); off += 4 * T
    out["end"] = off
    return out


def go(binary, d, tag, model_text, files=None, **cfg):
    """덱을 쓰고 surfmesh 를 돌린다 → (rc, 출력, json 또는 None, bin 또는 None)."""
    write(os.path.join(d, tag + ".k"), model_text)
    for name, text in (files or {}).items():
        write(os.path.join(d, name), text)
    kw = {"model": tag + ".k", "output": tag}
    kw.update(cfg)
    write_cfg(os.path.join(d, tag + ".yaml"), **kw)
    rc, out = run(binary, d, tag + ".yaml")
    jp, bp = os.path.join(d, tag + "_surfmesh.json"), os.path.join(d, tag + "_surfmesh.bin")
    js = json.load(open(jp, encoding="utf-8")) if os.path.exists(jp) else None
    bn = read_bin(bp) if os.path.exists(bp) else None
    return rc, out, js, bn


def tri_pts(bn, t):
    return [bn["pos"][3 * bn["idx"][3 * t + k]: 3 * bn["idx"][3 * t + k] + 3] for k in range(3)]


def normal(p):
    a = [p[1][i] - p[0][i] for i in range(3)]
    b = [p[2][i] - p[0][i] for i in range(3)]
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def signed_volume(bn, first=0, count=None):
    """닫힌 겉면의 부호 있는 부피(발산 정리 — 삼각형마다 p0·(p1×p2)/6). 감김이 다 바깥이면 +부피, 하나라도 뒤집히면 어긋난다."""
    count = bn["T"] - first if count is None else count
    v = 0.0
    for t in range(first, first + count):
        p0, p1, p2 = tri_pts(bn, t)
        c = (p1[1] * p2[2] - p1[2] * p2[1], p1[2] * p2[0] - p1[0] * p2[2], p1[0] * p2[1] - p1[1] * p2[0])
        v += (p0[0] * c[0] + p0[1] * c[1] + p0[2] * c[2]) / 6.0
    return v


def consistent(tag, js, bn, eid_pid=None, deck_nids=None):
    """JSON 과 .bin 이 서로 맞나 — 크기 · 수 · 파트 구간 · 꼭짓점 차례 · bbox · 번호."""
    ok = check("%s 머리 KRSM · version 1 · JSON 형식" % tag,
               bn["magic"] == b"KRSM" and bn["ver"] == 1 and js["format"] == "KRSM" and js["version"] == 1,
               (bn["magic"], bn["ver"], js.get("format"), js.get("version")))
    ok &= check("%s 바이트 수 = 20 + 16V + 16T = bin_bytes = 파일 크기" % tag,
                bn["size"] == bn["end"] == js["bin_bytes"] == 20 + 16 * bn["V"] + 16 * bn["T"],
                (bn["size"], bn["end"], js["bin_bytes"]))
    ok &= check("%s n_vertices · n_triangles · n_parts 가 JSON 과 같다" % tag,
                (bn["V"], bn["T"], bn["P"]) == (js["n_vertices"], js["n_triangles"], len(js["parts"])),
                ((bn["V"], bn["T"], bn["P"]), (js["n_vertices"], js["n_triangles"], len(js["parts"]))))
    ok &= check("%s bin 이름이 산출 파일 이름" % tag, js["bin"] == tag.lower() + "_surfmesh.bin", js["bin"])
    pids = [p["pid"] for p in js["parts"]]
    run_ok = pids == sorted(pids) and len(set(pids)) == len(pids)
    nxt = 0
    for p in js["parts"]:
        run_ok &= p["first_triangle"] == nxt
        nxt += p["triangle_count"]
    run_ok &= nxt == bn["T"]
    ok &= check("%s 파트 구간이 pid 오름차순으로 이어 붙고 합이 n_triangles" % tag, run_ok,
                [(p["pid"], p["first_triangle"], p["triangle_count"]) for p in js["parts"]])
    used = set(bn["idx"])
    ok &= check("%s 꼭짓점 차례가 범위 안 · 꼭짓점을 다 쓴다(압축)" % tag,
                all(i < bn["V"] for i in bn["idx"]) and used == set(range(bn["V"])), (len(used), bn["V"]))
    ok &= check("%s 꼭짓점 절점 번호가 겹치지 않는다" % tag, len(set(bn["nids"])) == bn["V"], bn["nids"])
    xs = [bn["pos"][3 * i: 3 * i + 3] for i in range(bn["V"])]
    mn = [min(v[k] for v in xs) for k in range(3)]
    mx = [max(v[k] for v in xs) for k in range(3)]
    ok &= check("%s bbox 가 .bin 위치와 같다" % tag,
                all(abs(a - b) < 1e-6 for a, b in zip(mn + mx, js["bbox_min"] + js["bbox_max"])),
                (mn, mx, js["bbox_min"], js["bbox_max"]))
    pb = True
    for p in js["parts"]:
        if not p["triangle_count"]:
            continue
        vs = set()
        for t in range(p["first_triangle"], p["first_triangle"] + p["triangle_count"]):
            vs.update(bn["idx"][3 * t: 3 * t + 3])
        pts = [bn["pos"][3 * i: 3 * i + 3] for i in vs]
        pmn = [min(v[k] for v in pts) for k in range(3)]
        pmx = [max(v[k] for v in pts) for k in range(3)]
        pb &= all(abs(a - b) < 1e-6 for a, b in zip(pmn + pmx, p["bbox_min"] + p["bbox_max"]))
    ok &= check("%s 파트 bbox 가 그 구간의 꼭짓점과 같다" % tag, pb, js["parts"])
    if eid_pid is not None:
        good = True
        for p in js["parts"]:
            for t in range(p["first_triangle"], p["first_triangle"] + p["triangle_count"]):
                good &= eid_pid.get(bn["eids"][t]) == p["pid"]
        ok &= check("%s 삼각형의 요소 번호가 덱 번호이고 제 파트 구간에 있다" % tag, good, bn["eids"])
    if deck_nids is not None:
        ok &= check("%s 꼭짓점 절점 번호가 덱 번호" % tag, set(bn["nids"]) <= set(deck_nids),
                    (sorted(bn["nids"]), sorted(deck_nids)))
    return ok


def main():
    if len(sys.argv) < 2:
        print("usage: test_surfmesh.py <KooRemapper 바이너리>")
        return 2
    binary = os.path.abspath(sys.argv[1])
    if not os.path.exists(binary):
        print("binary not found")
        return 2
    d = tempfile.mkdtemp(prefix="surfmesh_")
    try:
        body(binary, d)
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


def body(binary, d):
    print("[A HEX8 하나 → 면 6 · 삼각형 12 · 감김은 바깥]")
    rc, out, js, bn = go(binary, d, "a", deck(CUBE, solids=[(1, 1, list(range(1, 9)))]))
    if check("A-1 rc 0 · 두 파일", rc == 0 and js and bn, out[-300:]):
        check("A-2 면 6 · 삼각형 12 · 꼭짓점 8", js["faces"]["part_boundary"] == 6 and bn["T"] == 12 and bn["V"] == 8,
              (js["faces"], bn["T"], bn["V"]))
        check("A-3 파트 하나 · kind solid · n_elements 1 · 제목", js["parts"][0]["kind"] == "solid" and
              js["parts"][0]["n_elements"] == 1 and js["parts"][0]["title"] == "p1", js["parts"])
        c = (0.5, 0.5, 0.5)
        outward = all(sum(n * (q - cc) for n, q, cc in zip(normal(tri_pts(bn, t)),
                                                           [sum(p[k] for p in tri_pts(bn, t)) / 3 for k in range(3)], c)) > 0
                      for t in range(bn["T"]))
        check("A-4 ★삼각형 12개 모두 바깥을 본다(위상 표의 감김)", outward)
        check("A-5 interfaces 0 · degenerate 0 · 줄 요소 0 · 2차 뺀 것 없음",
              js["faces"]["interfaces"] == 0 and js["faces"]["degenerate"] == 0 and
              js["skipped"] == {"line_elements": 0, "second_order_pids": [], "unread_elements": {}, "second_order_reason": None},
              js["skipped"])
        check("A-6 mode part_boundary · pids_filter null · pids_missing []",
              js["mode"] == "part_boundary" and js["pids_filter"] is None and js["pids_missing"] == [],
              (js.get("mode"), js.get("pids_filter"), js.get("pids_missing")))
        consistent("A", js, bn, {1: 1}, range(1, 9))

    print("[B 면을 나눈 HEX8 둘 — 같은 파트 → 면 10 · 삼각형 20]")
    two = [(1, 1, [1, 2, 3, 4, 5, 6, 7, 8]), (2, 1, [5, 6, 7, 8, 9, 10, 11, 12])]
    rc, out, js, bn = go(binary, d, "b", deck(TWO, solids=two))
    if check("B-1 rc 0", rc == 0 and js and bn, out[-300:]):
        check("B-2 ★같은 파트가 나눈 면은 빠진다 — 면 10 · 삼각형 20", js["faces"]["part_boundary"] == 10 and bn["T"] == 20,
              (js["faces"], bn["T"]))
        check("B-3 interfaces 0", js["faces"]["interfaces"] == 0, js["faces"])
        consistent("B", js, bn, {1: 1, 2: 1})

    print("[C 같은 둘 — 다른 파트 → 면 12 · 삼각형 24 · interfaces 2 · 덱 번호 그대로]")
    # 번호를 일부러 띄운다 — 절점 101.. · 요소 501 · 502 · pid 7 · 3(차례가 뒤집힌 pid)
    twoC = [(501, 7, [101, 102, 103, 104, 105, 106, 107, 108]), (502, 3, [105, 106, 107, 108, 109, 110, 111, 112])]
    rc, out, js, bn = go(binary, d, "c", deck(TWO, solids=twoC, nid0=101))
    if check("C-1 rc 0", rc == 0 and js and bn, out[-300:]):
        check("C-2 ★두 파트 사이 면은 파트마다 남는다 — 면 12 · 삼각형 24", js["faces"]["part_boundary"] == 12 and bn["T"] == 24,
              (js["faces"], bn["T"]))
        check("C-3 interfaces 2", js["faces"]["interfaces"] == 2, js["faces"])
        check("C-4 파트가 pid 오름차순(3 · 7) · 각 12", [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(3, 12), (7, 12)],
              js["parts"])
        check("C-5 꼭짓점 12 · 절점 번호 101..112", bn["V"] == 12 and sorted(bn["nids"]) == list(range(101, 113)),
              sorted(bn["nids"]))
        check("C-6 요소 번호 501 · 502", sorted(set(bn["eids"])) == [501, 502], sorted(set(bn["eids"])))
        # 사이 면(z = 1)이 두 구간에 다 있고 감김이 서로 반대다(각자 바깥)
        nz = {}
        for p in js["parts"]:
            for t in range(p["first_triangle"], p["first_triangle"] + p["triangle_count"]):
                pts = tri_pts(bn, t)
                if all(abs(q[2] - 1.0) < 1e-9 for q in pts):
                    nz.setdefault(p["pid"], []).append(normal(pts)[2])
        check("C-7 ★사이 면(z=1)이 두 파트에 다 있고 각자 바깥을 본다(아래 요소 pid 7 은 +z · 위 요소 pid 3 은 -z)",
              len(nz.get(3, [])) == 2 and len(nz.get(7, [])) == 2 and all(v < 0 for v in nz[3]) and all(v > 0 for v in nz[7]),
              nz)
        # 위치가 절점 번호와 짝 — 절점 105 는 (0,0,1)
        k = bn["nids"].index(105)
        check("C-8 절점 105 의 위치가 덱 좌표 (0,0,1)", tuple(bn["pos"][3 * k: 3 * k + 3]) == (0.0, 0.0, 1.0),
              bn["pos"][3 * k: 3 * k + 3])
        consistent("C", js, bn, {501: 7, 502: 3}, range(101, 113))

    print("[D TET4 · PENTA6]")
    rc, out, js, bn = go(binary, d, "d", deck([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)],
                                              solids=[(1, 1, [1, 2, 3, 4, 4, 4, 4, 4])]))
    if check("D-1 rc 0", rc == 0 and js and bn, out[-300:]):
        check("D-2 ★TET4 → 면 4 · 삼각형 4 (육면체 표로 세면 가짜 면이 나온다)",
              js["faces"]["part_boundary"] == 4 and bn["T"] == 4 and bn["V"] == 4, (js["faces"], bn["T"]))
        consistent("D", js, bn, {1: 1})
    rc, out, js, bn = go(binary, d, "dp", deck([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (0, 1, 1)],
                                               solids=[(1, 1, [1, 2, 3, 3, 4, 5, 6, 6])]))
    if check("D-3 rc 0", rc == 0 and js and bn, out[-300:]):
        check("D-4 PENTA6 → 면 5 · 삼각형 8 (삼각 2 + 사각 3 → 6)", js["faces"]["part_boundary"] == 5 and bn["T"] == 8,
              (js["faces"], bn["T"]))

    print("[E 셸]")
    Q = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
    rc, out, js, bn = go(binary, d, "e", deck(Q, shells=[(9, 2, [1, 2, 3, 4])]))
    if check("E-1 rc 0", rc == 0 and js and bn, out[-300:]):
        check("E-2 셸 사각 → 삼각형 2 · kind shell", bn["T"] == 2 and js["parts"][0]["kind"] == "shell",
              (bn["T"], js["parts"]))
        tri = [tuple(bn["nids"][bn["idx"][3 * t + k]] for k in range(3)) for t in range(bn["T"])]
        check("E-3 쪼갬은 (0,1,2) · (0,2,3) — 요소 절점 차례 그대로", tri == [(1, 2, 3), (1, 3, 4)], tri)
        consistent("E", js, bn, {9: 2})
    rc, out, js, bn = go(binary, d, "e2", deck(Q, shells=[(9, 2, [1, 2, 3, 3])]))
    check("E-4 셸 삼각([a,b,c,c]) → 삼각형 1", rc == 0 and bn and bn["T"] == 1, (rc, bn and bn["T"], out[-200:]))
    rc, out, js, bn = go(binary, d, "e3", deck(Q, shells=[(9, 2, [1, 2, 3, 4]), (10, 2, [2, 3, 4, 1])]))
    if check("E-5 rc 0", rc == 0 and js and bn, out[-300:]):
        check("E-6 같은 파트의 같은 셸 둘 → 하나만(삼각형 2 · 앞 요소 9)", bn["T"] == 2 and set(bn["eids"]) == {9},
              (bn["T"], bn["eids"]))
        check("E-7 하나만 냈다고 notes 에 적는다", any("셸" in n and "하나만" in n for n in js["notes"]), js["notes"])

    print("[F 두께 셸 · 섞인 파트 · 셸과 솔리드 사이]")
    rc, out, js, bn = go(binary, d, "f", deck(CUBE, tshells=[(1, 4, list(range(1, 9)))]))
    if check("F-1 rc 0", rc == 0 and js and bn, out[-300:]):
        check("F-2 두께 셸 → 솔리드처럼 면 6 · 삼각형 12 · kind tshell", bn["T"] == 12 and js["parts"][0]["kind"] == "tshell",
              (bn["T"], js["parts"]))
    top = [(20, 1, [5, 6, 7, 8])]
    rc, out, js, bn = go(binary, d, "fm", deck(CUBE, solids=[(1, 1, list(range(1, 9)))], shells=top,
                                               parts={1: ("mix", "solid", 1)}))
    if check("F-3 rc 0", rc == 0 and js and bn, out[-300:]):
        check("F-4 솔리드 + 셸 한 파트 → kind mixed · 삼각형 14(셸은 따로 낸다) · interfaces 0",
              js["parts"][0]["kind"] == "mixed" and bn["T"] == 14 and js["faces"]["interfaces"] == 0,
              (js["parts"], bn["T"], js["faces"]))
    rc, out, js, bn = go(binary, d, "fs", deck(CUBE, solids=[(1, 1, list(range(1, 9)))], shells=[(20, 2, [5, 6, 7, 8])]))
    if check("F-5 rc 0", rc == 0 and js and bn, out[-300:]):
        check("F-6 솔리드 윗면에 다른 파트의 셸 → 그 면이 두 파트에 다 있다(interfaces 2)",
              js["faces"]["interfaces"] == 2 and bn["T"] == 14, (js["faces"], bn["T"]))

    print("[G 마스터 덱 — 기하가 *INCLUDE 안]")
    geo = deck(CUBE, solids=[(1, 1, list(range(1, 9)))], keyword=False)
    master = "*KEYWORD\n*INCLUDE\ngeo_inc.k\n*END\n"
    rc, out, js, bn = go(binary, d, "g", master, files={"geo_inc.k": geo})
    if check("G-1 rc 0 · 기하를 읽었다", rc == 0 and js and bn, out[-300:]):
        check("G-2 삼각형 12", bn["T"] == 12, bn["T"])
        check("G-3 notes 에 인클루드를 함께 읽었다고 적는다", any("인클루드" in n for n in js["notes"]), js["notes"])
        check("G-4 model 은 주 덱 이름", js["model"] == "g.k", js["model"])

    print("[H 2차 솔리드]")
    # 기하를 믿을 수 없는 2차(ELFORM 26 — 매뉴얼에 코너 차례가 없다) 파트 2 와 1차 HEX8 파트 1
    nodes = CUBE + [(2, 0, 0), (3, 0, 0), (2, 1, 0), (2, 0, 1)]
    h = deck(nodes, solids=[(1, 1, list(range(1, 9))), (2, 2, [9, 10, 11, 12, 12, 12, 12, 12])],
             parts={1: ("hex", "solid", 1), 2: ("t15", "solid", 26)})
    rc, out, js, bn = go(binary, d, "h", h)
    if check("H-1 ★믿을 수 없는 2차 파트가 있어도 rc 0 (거절하지 않는다)", rc == 0 and js and bn, out[-300:]):
        check("H-2 파트 1 만 낸다 · 삼각형 12", [p["pid"] for p in js["parts"]] == [1] and bn["T"] == 12,
              (js["parts"], bn["T"]))
        check("H-3 skipped.second_order_pids = [2] · 까닭에 PID 2 · ELFORM 26",
              js["skipped"]["second_order_pids"] == [2] and "PID 2" in (js["skipped"]["second_order_reason"] or "")
              and "26" in js["skipped"]["second_order_reason"], js["skipped"])
        consistent("H", js, bn, {1: 1})
    h2 = deck(nodes[8:], solids=[(2, 2, [1, 2, 3, 4, 4, 4, 4, 4])], parts={2: ("t15", "solid", 26)})
    rc, out, js, bn = go(binary, d, "h2", h2)
    check("H-4 남은 파트가 없으면 rc 1 · 파일 없음", rc == 1 and js is None and bn is None, (rc, out[-300:]))
    # 코너를 아는 2차(10절점 사면체 둘 · ELFORM 16 · 표준 꼴 — 노드 10칸 한 줄)
    corners = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1)]
    pts = list(corners)

    def nid(p):
        if p not in pts:
            pts.append(p)
        return pts.index(p) + 1
    els = []
    for cs in ([0, 1, 2, 3], [1, 2, 3, 4]):
        c = [corners[i] for i in cs]
        ten = [nid(c[0]), nid(c[1]), nid(c[2]), nid(c[3])]
        for a, b in ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)):
            ten.append(nid(tuple((c[a][k] + c[b][k]) / 2 for k in range(3))))
        els.append(ten)
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.9f%16.9f%16.9f" % (i, *p) for i, p in enumerate(pts, 1)]
    L.append("*ELEMENT_SOLID (ten nodes format)")
    for e, ten in enumerate(els, 1):
        L += ["%8d%8d" % (e, 1), "".join("%8d" % n for n in ten)]
    L += ["*PART", "tet10", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 16),
          "*MAT_ELASTIC", "%10d%10.4g%10.6g%10.4g" % (1, 7.85e-9, 210000, 0.3), "*END"]
    rc, out, js, bn = go(binary, d, "h3", "\n".join(L) + "\n")
    if check("H-5 코너를 아는 2차(TET10 ELFORM 16) rc 0", rc == 0 and js and bn, out[-300:]):
        check("H-6 코너로 낸다 — 사면체 둘이 한 면을 나눈다: 면 6 · 삼각형 6 · 꼭짓점 5(중간절점 없음)",
              js["faces"]["part_boundary"] == 6 and bn["T"] == 6 and bn["V"] == 5 and set(bn["nids"]) == {1, 2, 3, 4, 5},
              (js["faces"], bn["T"], bn["nids"]))
        check("H-7 notes 에 코너로 낸다고 적는다 · 뺀 것 없음",
              any("코너" in n for n in js["notes"]) and js["skipped"]["second_order_pids"] == [], (js["notes"], js["skipped"]))

    print("[I 거절 — 아무것도 쓰지 않는다]")
    rc, out, js, bn = go(binary, d, "i", deck(CUBE))
    check("I-1 요소가 없으면 rc 1 · 파일 없음 · 까닭", rc == 1 and js is None and bn is None and "요소가 없다" in out,
          (rc, out[-300:]))
    rc, out, js, bn = go(binary, d, "i2", deck(CUBE, solids=[(1, 1, list(range(1, 9)))]), max_triangles=11)
    check("I-2 max_triangles 11 < 12 → rc 1 · 파일 없음 · 수를 말한다", rc == 1 and js is None and bn is None and
          "12" in out and "max_triangles" in out, (rc, out[-300:]))
    rc, out, js, bn = go(binary, d, "i3", deck(CUBE, solids=[(1, 1, list(range(1, 9)))]), max_triangles=12)
    check("I-3 max_triangles 12 = 12 → rc 0(상한 포함)", rc == 0 and bn and bn["T"] == 12, (rc, out[-300:]))
    for bad in ("abc", "0", "1.5", "-3"):
        rc, out, js, bn = go(binary, d, "i4", deck(CUBE, solids=[(1, 1, list(range(1, 9)))]), max_triangles=bad)
        check("I-4 max_triangles: %s → rc 1 · 파일 없음" % bad, rc == 1 and js is None and bn is None, (rc, out[-200:]))
    # 쓰기 관문 — 산출(<output>_surfmesh.json)이 모델 파일 그 자체면 읽기 · 쓰기 전에 거절한다
    model = deck(CUBE, solids=[(1, 1, list(range(1, 9)))])
    write(os.path.join(d, "gd_surfmesh.json"), model)
    write_cfg(os.path.join(d, "gd.yaml"), model="gd_surfmesh.json", output="gd")
    rc, out = run(binary, d, "gd.yaml")
    check("I-5 산출이 모델과 같은 파일이면 rc 1 · 모델 그대로 · .bin 없음",
          rc == 1 and open(os.path.join(d, "gd_surfmesh.json")).read() == model and
          not os.path.exists(os.path.join(d, "gd_surfmesh.bin")), (rc, out[-300:]))

    print("[J 면이 없는 요소 — 세기만 한다]")
    extra = ["*ELEMENT_BEAM", "%8d%8d%8d%8d%8d" % (11, 5, 1, 2, 3), "%8d%8d%8d%8d%8d" % (12, 5, 2, 3, 4),
             "*ELEMENT_DISCRETE", "%8d%8d%8d%8d" % (13, 6, 1, 7)]
    rc, out, js, bn = go(binary, d, "j", deck(CUBE, solids=[(1, 1, list(range(1, 9)))], extra=extra))
    if check("J-1 rc 0", rc == 0 and js and bn, out[-300:]):
        check("J-2 skipped.line_elements = 3 (보 2 · 이산 1) · 삼각형은 솔리드의 12뿐",
              js["skipped"]["line_elements"] == 3 and bn["T"] == 12, (js["skipped"], bn["T"]))
        check("J-3 notes 에 키워드별 수", any("*ELEMENT_BEAM 2" in n and "*ELEMENT_DISCRETE 1" in n for n in js["notes"]),
              js["notes"])

    print("[K YAML 안의 상대 경로 = 그 YAML 폴더 기준]")
    os.makedirs(os.path.join(d, "cfg"), exist_ok=True)
    os.makedirs(os.path.join(d, "outk"), exist_ok=True)
    write(os.path.join(d, "kdeck.k"), deck(CUBE, solids=[(1, 1, list(range(1, 9)))]))
    write_cfg(os.path.join(d, "cfg", "k.yaml"), model="../kdeck.k", output="../outk/k")
    rc, out = run(binary, d, "cfg/k.yaml")
    check("K-1 cfg/k.yaml 의 ../outk/k → outk/ 에 두 파일", rc == 0 and
          os.path.exists(os.path.join(d, "outk", "k_surfmesh.bin")) and
          os.path.exists(os.path.join(d, "outk", "k_surfmesh.json")), (rc, out[-300:]))
    write_cfg(os.path.join(d, "cfg", "kq.yaml"), model='"../kdeck.k"   # 따옴표 · 주석', output="'../outk/kq'")
    rc, out = run(binary, d, "cfg/kq.yaml")
    check("K-2 따옴표를 벗기고 주석을 뗀다", rc == 0 and os.path.exists(os.path.join(d, "outk", "kq_surfmesh.bin")),
          (rc, out[-300:]))

    print("[M 쓰다 멈추면(디스크 참) — rc 1 · 반쪽 산출을 남기지 않는다]")
    if os.path.exists("/dev/full"):
        for which, other in (("bin", "json"), ("json", "bin")):
            tag = "m" + which
            write(os.path.join(d, tag + ".k"), deck(CUBE, solids=[(1, 1, list(range(1, 9)))]))
            write_cfg(os.path.join(d, tag + ".yaml"), model=tag + ".k", output=tag)
            write(os.path.join(d, tag + "_surfmesh." + other), "stale — 앞선 실행의 산출\n")   # 앞선 실행이 남긴 짝
            os.symlink("/dev/full", os.path.join(d, tag + "_surfmesh." + which))
            rc, out = run(binary, d, tag + ".yaml")
            check("M .%s 가 /dev/full → rc 1 · 「멈췄다」 · 앞선 실행의 .%s 도 지운다(짝이 어긋나지 않게)" % (which, other),
                  rc == 1 and "멈췄다" in out and not os.path.exists(os.path.join(d, tag + "_surfmesh." + other)),
                  (rc, out[-300:]))
    else:
        print("  (건너뜀 — /dev/full 이 없다)")
    # 거절(쓰기 전)이면 아무것도 건드리지 않는다 — 앞선 실행의 같은 이름 산출은 그대로
    write(os.path.join(d, "mr.k"), deck(CUBE, solids=[(1, 1, list(range(1, 9)))]))
    write_cfg(os.path.join(d, "mr.yaml"), model="mr.k", output="mr", max_triangles=11)
    for ext in ("bin", "json"):
        write(os.path.join(d, "mr_surfmesh." + ext), "old " + ext + "\n")
    rc, out = run(binary, d, "mr.yaml")
    check("M 거절(max_triangles)이면 앞선 실행의 두 산출을 건드리지 않는다",
          rc == 1 and all(open(os.path.join(d, "mr_surfmesh." + e)).read() == "old %s\n" % e for e in ("bin", "json")), (rc, out[-200:]))

    print("[N `*NODE` 에 없는 절점 — 그 삼각형만 빼고 적는다]")
    rc, out, js, bn = go(binary, d, "n", deck(CUBE[:7], solids=[(1, 1, [1, 2, 3, 4, 5, 6, 7, 99])]))
    if check("N-1 rc 0", rc == 0 and js and bn, out[-300:]):
        # 절점 99(8번째 꼭짓점)는 면 셋(i- · j+ · k+)에 든다 — 그 면의 삼각형 중 99 를 쓰는 것만 빠진다
        check("N-2 99 를 쓰는 삼각형만 빠진다 · 꼭짓점 7 · 99 없음 · notes",
              99 not in bn["nids"] and bn["V"] == 7 and bn["T"] == 12 - 4 and
              any("없는 절점" in n for n in js["notes"]), (bn["T"], bn["nids"], js["notes"]))
        consistent("N", js, bn, {1: 1})

    print("[O outer_only — 덱 전체의 바깥 면]")
    rc, out, js, bn = go(binary, d, "oc", deck(TWO, solids=twoC, nid0=101), outer_only="true")
    if check("O-1 rc 0", rc == 0 and js and bn, out[-300:]):
        check("O-2 ★다른 파트 HEX8 둘 → 면 10 · 삼각형 20 · 파트마다 10(사이 면은 바깥이 아니다)",
              js["faces"]["part_boundary"] == 10 and bn["T"] == 20 and
              [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(3, 10), (7, 10)], (js["faces"], js["parts"]))
        check("O-3 mode outer · interfaces 0", js["mode"] == "outer" and js["faces"]["interfaces"] == 0,
              (js["mode"], js["faces"]))
        c3 = {501: (0.5, 0.5, 0.5), 502: (0.5, 0.5, 1.5)}
        outward = all(sum(n * (q - cc) for n, q, cc in zip(normal(tri_pts(bn, t)),
                                                           [sum(p[k] for p in tri_pts(bn, t)) / 3 for k in range(3)],
                                                           c3[bn["eids"][t]])) > 0 for t in range(bn["T"]))
        check("O-4 감김은 그대로 바깥", outward)
        consistent("OC", js, bn, {501: 7, 502: 3}, range(101, 113))
    rc, out, js, bn = go(binary, d, "ob", deck(TWO, solids=two), outer_only="true")
    check("O-5 같은 파트 HEX8 둘 → 삼각형 20", rc == 0 and bn and bn["T"] == 20, (rc, bn and bn["T"], out[-200:]))
    rc, out, js, bn = go(binary, d, "ofs", deck(CUBE, solids=[(1, 1, list(range(1, 9)))], shells=[(20, 2, [5, 6, 7, 8])]),
                         outer_only="true")
    if check("O-6 rc 0", rc == 0 and js and bn, out[-300:]):
        check("O-7 ★셸이 덮은 솔리드 윗면은 바깥이 아니고 셸은 낸다 — 솔리드 10 + 셸 2 (surfview 는 둘 다 지워 10 · 구멍)",
              [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(1, 10), (2, 2)] and
              js["faces"]["part_boundary"] == 6, (js["parts"], js["faces"]))
    fs2 = deck(CUBE, solids=[(1, 1, list(range(1, 9)))], shells=[(20, 2, [5, 6, 7, 8]), (21, 3, [5, 6, 7, 8])])
    rc, out, js, bn = go(binary, d, "ofs2", fs2, outer_only="true")
    if check("O-8 rc 0", rc == 0 and js and bn, out[-300:]):
        check("O-9 파트를 건넌 같은 셸은 하나(파트 번호가 작은 2) · 파트 3 은 구간 0 · notes",
              [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(1, 10), (2, 2), (3, 0)] and
              js["parts"][2]["bbox_min"] is None and any("하나만" in n for n in js["notes"]), (js["parts"], js["notes"]))
    rc, out, js, bn = go(binary, d, "ofs3", fs2, outer_only="true", pids="[3]")
    check("O-10 pids [3] 이면 그 셸을 낸다(고른 파트 가운데 하나) · 솔리드는 고르지 않았다",
          rc == 0 and js and [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(3, 2)], (rc, js and js["parts"], out[-200:]))
    rc, out, js, bn = go(binary, d, "oa", deck(CUBE, solids=[(1, 1, list(range(1, 9)))]), outer_only="true")
    check("O-11 파트 하나 덱은 두 갈래가 같다(삼각형 12)", rc == 0 and bn and bn["T"] == 12, (rc, out[-200:]))
    for bad in ("maybe", "2"):
        rc, out, js, bn = go(binary, d, "obad", deck(CUBE, solids=[(1, 1, list(range(1, 9)))]), outer_only=bad)
        check("O-12 outer_only: %s → rc 1 · 파일 없음" % bad, rc == 1 and js is None and bn is None, (rc, out[-200:]))

    print("[P pids — 고른 파트만]")
    COL = [(x, y, z) for z in range(4) for (x, y) in ((0, 0), (1, 0), (1, 1), (0, 1))]
    col = deck(COL, solids=[(10 + z, z + 1, [4 * z + k for k in range(1, 9)]) for z in range(3)])   # 파트 1 · 2 · 3 을 쌓았다
    rc, out, js, bn = go(binary, d, "pc", col, pids="[2]")
    if check("P-1 rc 0", rc == 0 and js and bn, out[-300:]):
        check("P-2 파트별 · pids [2] → 파트 2 만 · 삼각형 12(제 경계를 그대로)",
              [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(2, 12)] and js["pids_filter"] == [2] and
              js["pids_missing"] == [], (js["parts"], js["pids_filter"]))
        consistent("PC", js, bn, {11: 2})
    rc, out, js, bn = go(binary, d, "pco", col, pids="[2]", outer_only="true")
    check("P-3 ★바깥 · pids [2] → 덱 전체로 가린 뒤 파트 2 만 — 옆면 넷 · 삼각형 8",
          rc == 0 and js and [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(2, 8)] and js["mode"] == "outer",
          (rc, js and js["parts"], out[-200:]))
    write(os.path.join(d, "pcl.k"), col)
    write(os.path.join(d, "pcl.yaml"), "model: pcl.k\noutput: pcl\npids:\n  - 2   # 가운데\n  - 3\n")
    rc, out = run(binary, d, "pcl.yaml")
    js = json.load(open(os.path.join(d, "pcl_surfmesh.json"))) if rc == 0 else None
    check("P-4 아래 `- n` 목록 꼴 · 파트 2 · 3 → 삼각형 24 · interfaces 2(고른 파트끼리)",
          js and js["pids_filter"] == [2, 3] and js["n_triangles"] == 24 and js["faces"]["interfaces"] == 2, (rc, out[-200:]))
    rc, out, js, bn = go(binary, d, "pcs", col, pids="3")
    check("P-5 한 값 꼴 pids: 3", rc == 0 and js and js["pids_filter"] == [3] and bn["T"] == 12, (rc, out[-200:]))
    rc, out, js, bn = go(binary, d, "pcn", col, pids="null")
    check("P-6 pids: null → 덱 전체(pids_filter null)", rc == 0 and js and js["pids_filter"] is None and bn["T"] == 36,
          (rc, out[-200:]))
    rc, out, js, bn = go(binary, d, "pcm", col, pids="[2, 99]")
    if check("P-7 없는 번호가 섞여도 rc 0", rc == 0 and js and bn, out[-300:]):
        check("P-8 pids_missing [99] · notes 에 99", js["pids_missing"] == [99] and
              any("99" in n and "pids" in n for n in js["notes"]) and [p["pid"] for p in js["parts"]] == [2],
              (js["pids_missing"], js["notes"]))
    rc, out, js, bn = go(binary, d, "pcx", col, pids="[98, 99]")
    check("P-9 고른 번호가 하나도 없으면 rc 1 · 파일 없음 · 까닭", rc == 1 and js is None and bn is None and "98" in out,
          (rc, out[-300:]))
    rc, out, js, bn = go(binary, d, "pct", col, pids="[2]", max_triangles=12)
    check("P-10 ★max_triangles 는 고른 뒤의 수에(전체 36 · 고른 12 ≤ 12 → rc 0)", rc == 0 and bn and bn["T"] == 12,
          (rc, out[-200:]))
    rc, out, js, bn = go(binary, d, "pct2", col, pids="[2]", max_triangles=11)
    check("P-11 고른 12 > 11 → rc 1 · 파일 없음", rc == 1 and js is None and bn is None, (rc, out[-200:]))
    for bad in ("[]", "[a]", "[1.5]", "[0]", "[2,]", "[2"):
        rc, out, js, bn = go(binary, d, "pbad", col, pids=bad)
        check("P-12 pids: %s → rc 1 · 파일 없음" % bad, rc == 1 and js is None and bn is None, (rc, out[-200:]))
    # 3x3x3 덩이의 가운데 요소만 파트 2 — 바깥 갈래에서 고르면 바깥 면이 없다
    G = [(i, j, k) for k in range(4) for j in range(4) for i in range(4)]
    nid = lambda i, j, k: 1 + i + 4 * j + 16 * k
    blk = []
    for k in range(3):
        for j in range(3):
            for i in range(3):
                cs = [nid(i, j, k), nid(i + 1, j, k), nid(i + 1, j + 1, k), nid(i, j + 1, k)]
                cs += [n + 16 for n in cs]
                blk.append((1 + i + 3 * j + 9 * k, 2 if (i, j, k) == (1, 1, 1) else 1, cs))
    rc, out, js, bn = go(binary, d, "pin", deck(G, solids=blk), pids="[2]", outer_only="true")
    check("P-13 바깥 · 속에 묻힌 파트만 고르면 낼 것이 없다 → rc 1 · 파일 없음 · 까닭", rc == 1 and js is None and bn is None and
          "바깥 면이 없다" in out, (rc, out[-300:]))
    rc, out, js, bn = go(binary, d, "pin2", deck(G, solids=blk), pids="[2]")
    check("P-14 파트별 · 같은 파트 → 제 경계 12", rc == 0 and bn and bn["T"] == 12, (rc, out[-200:]))
    rc, out, js, bn = go(binary, d, "pin3", deck(G, solids=blk), outer_only="true")
    check("P-15 바깥 · 3x3x3 덩이 → 바깥 54면 · 삼각형 108 · 파트 2 는 구간 0",
          rc == 0 and js and js["faces"]["part_boundary"] == 54 and bn["T"] == 108 and
          [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(1, 108), (2, 0)], (rc, js and js["faces"], out[-200:]))
    # 2차 — 고르지 않은 파트의 뺌은 파트별 갈래가 적지 않고, 바깥 갈래는 적는다(덱 전체로 셈한다)
    nodes2 = CUBE + [(2, 0, 0), (3, 0, 0), (2, 1, 0), (2, 0, 1)]
    h = deck(nodes2, solids=[(1, 1, list(range(1, 9))), (2, 2, [9, 10, 11, 12, 12, 12, 12, 12])],
             parts={1: ("hex", "solid", 1), 2: ("t15", "solid", 26)})
    rc, out, js, bn = go(binary, d, "p2a", h, pids="[1]")
    check("P-16 파트별 · pids [1] — 고르지 않은 2차 파트는 적지 않는다", rc == 0 and js and
          js["skipped"]["second_order_pids"] == [] and js["skipped"]["second_order_reason"] is None, (rc, js and js["skipped"]))
    rc, out, js, bn = go(binary, d, "p2b", h, pids="[1]", outer_only="true")
    check("P-17 바깥 · pids [1] — 덱 전체로 셈하니 뺀 2차 파트를 적는다", rc == 0 and js and
          js["skipped"]["second_order_pids"] == [2], (rc, js and js["skipped"]))

    print("[Q 옵션 변형 요소 카드 — 리더가 읽어 그린다(2026-12-04 · D17) · 읽지 않는 꼴은 말없이 사라지지 않는다]")
    TWOK = "".join("%8d%16.6f%16.6f%16.6f\n" % (i, *p) for i, p in enumerate(TWO, 1))
    ortho = ("*KEYWORD\n*NODE\n" + TWOK + "*ELEMENT_SOLID\n" + "%8d%8d" % (1, 1) + "".join("%8d" % i for i in range(1, 9)) + "\n"
             "*ELEMENT_SOLID_ORTHO\n" + "%8d%8d" % (2, 2) + "".join("%8d" % i for i in range(5, 13)) + "\n" +
             "%16.6f%16.6f%16.6f\n%16.6f%16.6f%16.6f\n" % (1, 0, 0, 0, 1, 0) +
             "*PART\np1\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n" % (1, 1, 1, 1, 1) +
             "*PART\np2\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n*END\n" % (2, 2, 1, 2, 1))
    rc, out, js, bn = go(binary, d, "q1", ortho)
    if check("Q-1 _ORTHO 파트가 있어도 rc 0", rc == 0 and js and bn, out[-300:]):
        ue = js["skipped"]["unread_elements"]
        check("Q-2 ★skipped.unread_elements 가 비었다 · 「그리지 않았다」 말이 없다(_ORTHO 를 리더가 읽는다 — 예전엔 그 파트가 빠졌다)",
              ue == {} and not any("그리지 않았다" in n for n in js["notes"]), (ue, js["notes"]))
        check("Q-3 ★두 파트를 다 낸다 — 1 (12) · _ORTHO 의 2 (12)",
              [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(1, 12), (2, 12)], js["parts"])
    # 20절점 육면체를 *ELEMENT_SOLID_H20 으로만 적은 덱 — 코너로 그린다
    C20 = CUBE + [tuple((CUBE[a][k] + CUBE[b][k]) / 2 for k in range(3)) for a, b in
                  ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))]
    h20 = ("*KEYWORD\n*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % (i, *p) for i, p in enumerate(C20, 1)) +
           "*ELEMENT_SOLID_H20\n%8d%8d\n" % (1, 1) + "".join("%8d" % n for n in range(1, 11)) + "\n" +
           "".join("%8d" % n for n in range(11, 21)) + "\n" +
           "*PART\nh20\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n*END\n" % (1, 1, 1, 1, 23))
    rc, out, js, bn = go(binary, d, "q2", h20)
    check("Q-4 ★_H20 카드만 있는 덱 → rc 0 · 파트 1 을 코너로(12) · 「2차 솔리드 … 코너로 그린다」",
          rc == 0 and js and [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(1, 12)] and
          any("코너로 그린다" in n for n in js["notes"]), (rc, out[-300:]))
    # 인클루드 안의 COMPOSITE 셸 · TSHELL_BETA 도 읽어 그린다
    inc = ("*ELEMENT_SHELL_COMPOSITE\n" + "%8d%8d%8d%8d%8d%8d\n" % (3, 3, 5, 6, 7, 8) + "%10d%10.3f%10.3f\n" % (1, 0.1, 0.0) +
           "*ELEMENT_TSHELL_BETA\n" + "%8d%8d" % (4, 4) + "".join("%8d" % i for i in range(5, 13)) + "\n%16.6f\n" % 0.0)
    master = ("*KEYWORD\n*NODE\n" + TWOK + "*ELEMENT_SOLID\n" + "%8d%8d" % (1, 1) + "".join("%8d" % i for i in range(1, 9)) +
              "\n*INCLUDE\nq3_inc.k\n*PART\np1\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n*END\n" % (1, 1, 1, 1, 1))
    rc, out, js, bn = go(binary, d, "q3", master, files={"q3_inc.k": inc})
    if check("Q-5 rc 0", rc == 0 and js and bn, out[-300:]):
        ue = js["skipped"]["unread_elements"]
        check("Q-6 ★인클루드 안의 *ELEMENT_SHELL_COMPOSITE(셸 사각 2) · *ELEMENT_TSHELL_BETA(12)도 그린다 · unread_elements 비었다",
              ue == {} and [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(1, 12), (3, 2), (4, 12)],
              (ue, js["parts"]))
    rc, out, js, bn = go(binary, d, "q4", ortho, pids="[2]")
    check("Q-7 ★pids 가 _ORTHO 파트만 고르면 그 파트만(12) · rc 0", rc == 0 and js and
          [(p["pid"], p["triangle_count"]) for p in js["parts"]] == [(2, 12)], (rc, out[-300:]))
    # 리더가 아직 읽지 않는 꼴 — COMPOSITE 를 다른 옵션과 쌓은 변형. 그 파트는 그리지 못하고 그렇다고 적는다(예전 길 그대로)
    stacked = ortho.replace("*ELEMENT_SOLID_ORTHO\n" + "%8d%8d" % (2, 2) + "".join("%8d" % i for i in range(5, 13)) + "\n" +
                            "%16.6f%16.6f%16.6f\n%16.6f%16.6f%16.6f\n" % (1, 0, 0, 0, 1, 0),
                            "*ELEMENT_SHELL_COMPOSITE_OFFSET\n" + "%8d%8d%8d%8d%8d%8d\n" % (3, 3, 5, 6, 7, 8) +
                            "%10d%10.3f%10.3f\n" % (1, 0.1, 0.0))
    rc, out, js, bn = go(binary, d, "q4b", stacked)
    if check("Q-7b 읽지 않는 꼴(*ELEMENT_SHELL_COMPOSITE_OFFSET)이 있어도 rc 0", rc == 0 and js, out[-300:]):
        ue = js["skipped"]["unread_elements"]
        check("Q-7c 그 꼴은 skipped.unread_elements 에 · notes 에 그리지 않았다고(말없이 사라지지 않는다)",
              list(ue) == ["*ELEMENT_SHELL_COMPOSITE_OFFSET"] and
              any("*ELEMENT_SHELL_COMPOSITE_OFFSET" in n and "그리지 않았다" in n for n in js["notes"]), (ue, js["notes"]))

    beams = deck(CUBE, extra=["*ELEMENT_BEAM", "%8d%8d%8d%8d%8d" % (11, 5, 1, 2, 3)])
    rc, out, js, bn = go(binary, d, "q5", beams)
    check("Q-8 보만 있는 덱 → rc 1 · 「줄 · 점 요소만 있다」(「기하가 없다」 가 아니다)", rc == 1 and js is None and
          "줄 · 점 요소만" in out and "*ELEMENT_BEAM 1" in out, (rc, out[-200:]))

    print("[R 감김 · 찌그러진 면 셈 · 빠진 절점 뒤 구간 — 살아남은 변이를 잡는다]")
    rc, out, js, bn = go(binary, d, "r1", deck([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], solids=[(1, 1, [1, 2, 3, 4, 4, 4, 4, 4])]))
    check("R-1 ★TET4 겉면의 부호 있는 부피 = +1/6(삼각면 감김이 다 바깥)", rc == 0 and bn and abs(signed_volume(bn) - 1 / 6) < 1e-6,
          bn and signed_volume(bn))
    rc, out, js, bn = go(binary, d, "r2", deck([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (0, 1, 1)],
                                               solids=[(1, 1, [1, 2, 3, 3, 4, 5, 6, 6])]))
    check("R-2 ★PENTA6 겉면의 부호 있는 부피 = +0.5", rc == 0 and bn and abs(signed_volume(bn) - 0.5) < 1e-6, bn and signed_volume(bn))
    rc, out, js, bn = go(binary, d, "r3", deck(CUBE, solids=[(1, 1, list(range(1, 9)))]))
    check("R-3 HEX8 겉면의 부호 있는 부피 = +1", rc == 0 and bn and abs(signed_volume(bn) - 1.0) < 1e-6, bn and signed_volume(bn))
    # 육면체 꼴로 적은 쐐기(정규화되지 않은 꼴 — 육면체 표로 떨군다): 윗면 [5,5,6,6] 은 찌그러진 면이다
    wedge = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0.5, 0, 1), (0.5, 1, 1)]
    rc, out, js, bn = go(binary, d, "r4", deck(wedge, solids=[(1, 1, [1, 2, 3, 4, 5, 5, 6, 6])]))
    if check("R-4 rc 0", rc == 0 and js and bn, out[-300:]):
        check("R-5 ★`1 2 3 4 5 5 6 6` → 찌그러진 면 1 · 면 5 · 삼각형 8 · 부피 +0.5",
              js["faces"]["degenerate"] == 1 and js["faces"]["part_boundary"] == 5 and bn["T"] == 8 and
              abs(signed_volume(bn) - 0.5) < 1e-6, (js["faces"], bn["T"], signed_volume(bn)))
    # 파트 1 이 *NODE 에 없는 절점(99)을 쓴다 — 뺀 뒤 파트 구간을 다시 잰다
    two99 = deck(TWO, solids=[(1, 1, [1, 2, 3, 4, 5, 6, 7, 99]), (2, 2, [5, 6, 7, 8, 9, 10, 11, 12])])
    rc, out, js, bn = go(binary, d, "r5", two99)
    if check("R-6 rc 0", rc == 0 and js and bn, out[-300:]):
        check("R-7 ★구간 [(1,0,8),(2,8,12)] · 삼각형이 다 제 파트 것",
              [(p["pid"], p["first_triangle"], p["triangle_count"]) for p in js["parts"]] == [(1, 0, 8), (2, 8, 12)],
              js["parts"])
        consistent("R5", js, bn, {1: 1, 2: 2})

    print("[S 셸 꼴 — 빈 N4 · 찌그러진 사각]")
    Q4 = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1)]
    blank = deck(Q4, parts={1: ("p1", "shell", 16)}).replace("*PART", "*ELEMENT_SHELL\n%8d%8d%8d%8d%8d%8s\n*PART" % (1, 1, 1, 2, 3, ""), 1)
    rc, out, js, bn = go(binary, d, "s1", blank)
    check("S-1 ★넷째 칸이 빈 삼각 셸 → 삼각형 1 · 빠진 절점 알림 없음", rc == 0 and bn and bn["T"] == 1 and
          not any("없는 절점" in n for n in js["notes"]) and "없는 절점" not in out, (rc, bn and bn["T"], js and js["notes"]))
    rc, out, js, bn = go(binary, d, "s2", deck(Q4, shells=[(1, 1, [1, 2, 3, 0])]))
    check("S-2 넷째 칸이 0 인 삼각 셸 → 삼각형 1 · 알림 없음", rc == 0 and bn and bn["T"] == 1 and js["notes"] == [],
          (rc, bn and bn["T"], js and js["notes"]))
    rc, out, js, bn = go(binary, d, "s3", deck(Q4, shells=[(1, 1, [1, 2, 3, 2]), (2, 1, [5, 6, 5, 7])]))
    if check("S-3 rc 0", rc == 0 and js and bn, out[-300:]):
        tri = [tuple(bn["nids"][bn["idx"][3 * t + k]] for k in range(3)) for t in range(bn["T"])]
        check("S-4 ★찌그러진 사각 셸 `1 2 3 2` · `5 6 5 7` → 겹친 절점을 빼고 삼각형 하나씩(1,2,3) · (5,6,7) · 면 2",
              tri == [(1, 2, 3), (5, 6, 7)] and js["faces"]["part_boundary"] == 2, (tri, js["faces"]))
    rc, out, js, bn = go(binary, d, "s4", deck(Q4, shells=[(1, 1, [1, 2, 1, 2])]))
    check("S-5 고유 절점 둘 → 찌그러진 면 1 · 낼 삼각형 없음(rc 1)", rc == 1 and js is None and "찌그러졌다" in out, (rc, out[-200:]))

    print("[T 바깥 + pids — 고르지 않은 셸은 덮지 않는다]")
    rc, out, js, bn = go(binary, d, "t1", deck(CUBE, solids=[(1, 1, list(range(1, 9)))], shells=[(20, 2, [5, 6, 7, 8])]),
                         outer_only="true", pids="[1]")
    check("T-1 ★pids [1] 이면 파트 2 셸 아래 윗면도 낸다 — 삼각형 12 · 부피 +1(구멍 없음)",
          rc == 0 and bn and bn["T"] == 12 and abs(signed_volume(bn) - 1.0) < 1e-6, (rc, bn and bn["T"], out[-200:]))

    print("[U 유한하지 않은 좌표 · 겹친 pids 키]")
    for tag, val in (("u1", "1.0e39"), ("u2", "nan")):
        txt = deck(CUBE, solids=[(1, 1, list(range(1, 9)))])
        lines = txt.split("\n")
        k = next(i for i, l in enumerate(lines) if l.startswith("%8d" % 8) and len(l) == 56)
        lines[k] = "%8d%16s%16s%16s" % (8, "0.0", "1.0", val)
        rc, out, js, bn = go(binary, d, tag, "\n".join(lines))
        check("U-1 ★절점 8 좌표 %s → 그 절점의 삼각형만 뺀다(8) · bbox 가 유한 · 알림" % val,
              rc == 0 and bn and bn["T"] == 8 and all(abs(v) < 2 for v in js["bbox_min"] + js["bbox_max"]) and
              any("유한하지 않은" in n for n in js["notes"]), (rc, js and (js["bbox_min"], js["bbox_max"], js["notes"])))
    write(os.path.join(d, "u3.k"), col)
    write(os.path.join(d, "u3.yaml"), "model: u3.k\noutput: u3\npids: [1]\npids: [2]\n")
    rc, out = run(binary, d, "u3.yaml")
    js = json.load(open(os.path.join(d, "u3_surfmesh.json"))) if rc == 0 else None
    check("U-2 겹친 pids 키는 뒤의 것이 이긴다([2])", js and js["pids_filter"] == [2], (rc, out[-200:]))

    print("[L 되풀이해도 같은 바이트]")
    a1 = open(os.path.join(d, "c_surfmesh.bin"), "rb").read() if os.path.exists(os.path.join(d, "c_surfmesh.bin")) else b""
    rc, out = run(binary, d, "c.yaml")
    a2 = open(os.path.join(d, "c_surfmesh.bin"), "rb").read() if os.path.exists(os.path.join(d, "c_surfmesh.bin")) else b"x"
    check("L-1 같은 덱을 두 번 돌리면 .bin 이 바이트까지 같다", rc == 0 and a1 == a2 and a1, rc)


if __name__ == "__main__":
    sys.exit(main())
