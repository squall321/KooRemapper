#!/usr/bin/env python3
# deck_variants 가 후보마다 번호 그대로의 덱을 짓고(값 지문 이름 · 같은 지문 건너뜀) valid 밖 · 꼴 밖을 거절하는지 보는 회귀 시험
"""`deck_variants` — 기준 덱을 한 번 읽어 설계 변수 후보 N 개를 덱 N 개로(DF-RL4 모프 기저 + DF-RL5 덱 변수 · 계약 §7 · §8).

왜 이 시험이 있나 (2026-12-19).

  사용자 결정(12-12 「묻는 것 여덟」 4) — 일괄 덱은 `variants/<일괄 열쇠 12>/<값 지문 12>.k` · 같은 값 지문이면 다시 안 짓는다 · 기저 적용과 덱 변수는
  한 C++ op(기준 덱 한 번 읽고 후보 N 개 · 번호 그대로 검사 · 같은 품질 관문). 12-15 — 간격 목표 · 맞대기를 첫 판에. 12-19 — 기저 nonlinearity 는
  후보마다 보고에 싣고 거절 · 경고는 하지 않는다. 계획 시험 K4 — 기저 하나 × 다섯 값 → 덱 다섯 · 절점 번호 같음 · 뒤집힘 0 · valid 밖 거절 · 같은 값
  다시 부르면 새로 0.

신탁(이 시험이 따로 잰다 — 바이너리의 보고를 믿지 않는다).
  · 파일 이름 — pyKooCAE `normalize_values` + `candidate_id` 의 사본(아래 py_norm · py_id)으로 잰 값 지문
  · 모프 — 산출 좌표 = 덱 좌표 + (값 − 1.0) / 0.06 × 변위장(이 시험이 basis_rib_t.bin 을 머리의 layout 대로 읽는다) · 나머지 절점은 그대로
  · 번호 — 산출의 절점 번호 집합 · 요소(번호 · PID · 절점)가 기준과 같다
  · 셸 두께 · 섹션 사본 · 접촉 FS · 질량 카드 · 옮김 · 회전 · 간격 — 이 시험이 덱 글을 읽어 잰다

usage: test_deck_variants.py <KooRemapper 바이너리>
"""
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
EX = os.path.join(REPO, "examples", "deck_variants")
FAILS = []


def check(name, cond, detail=""):
    print("  %-78s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s%s" % (name, ("   " + str(detail).strip()[:400]) if detail else ""))


# ── pyKooCAE Runner/StudyLedger.py normalize_values · candidate_id 의 사본(계약 §7 v1.6 — 신탁) ──────────────────────
def py_norm(variables, values):
    out = {}
    for v in variables:
        n, x = v["name"], values[v["name"]]
        if "choices" in v:
            hit = [c for c in v["choices"] if c == x and type(c) is not bool and type(x) is not bool]
            out[n] = hit[0]
            continue
        lo, hi = v["bounds"]
        if v.get("integer"):
            out[n] = int(math.floor(x + 0.5))
        else:
            xf = float("%.6g" % float(x)) + 0.0
            out[n] = min(max(xf, float(lo)), float(hi))
    return out


def py_id(vals):
    text = json.dumps([[n, vals[n]] for n in sorted(vals)], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


# ── 덱 읽기 ───────────────────────────────────────────────────────────────────────
def read_deck(path):
    nodes, elems, kw = {}, {}, None
    for ln in open(path, encoding="utf-8", errors="replace"):
        ln = ln.rstrip("\r\n")
        if ln.startswith("$"):
            continue
        if ln.startswith("*"):
            kw = ln.strip().upper()
            continue
        if not ln.strip():
            continue
        if kw == "*NODE":
            nodes[int(ln[0:8])] = (float(ln[8:24]), float(ln[24:40]), float(ln[40:56]))
        elif kw in ("*ELEMENT_SOLID", "*ELEMENT_SHELL"):
            f = [int(ln[i:i + 8]) for i in range(0, len(ln.rstrip()), 8)]
            elems[f[0]] = (f[1], tuple(f[2:]))
    return nodes, elems


def blocks(path, name):
    """키워드 name 의 블록마다 데이터 줄(주석 뺌)"""
    out, cur = [], None
    for ln in open(path, encoding="utf-8", errors="replace"):
        ln = ln.rstrip("\r\n")
        if ln.startswith("*"):
            cur = [] if ln.strip().upper() == name else None
            if cur is not None:
                out.append(cur)
            continue
        if cur is not None and not ln.startswith("$"):
            cur.append(ln)
    return out


def section_t(path, secid):
    for kwd in ("*SECTION_SHELL_TITLE", "*SECTION_SHELL"):
        for b in blocks(path, kwd):
            rows = b[1:] if kwd.endswith("_TITLE") else b
            if rows and rows[0][:10].strip() and int(rows[0][:10]) == secid:
                return [rows[1][i:i + 10].strip() for i in range(0, 40, 10)]
    return None


def part_secid(path, pid):
    for b in blocks(path, "*PART"):
        rows = [r for r in b if r.strip()]
        if len(rows) >= 2 and int(rows[1][:10]) == pid:
            return int(rows[1][10:20])
    return None


def read_field(head_path):
    h = json.load(open(head_path, encoding="utf-8"))
    data = open(os.path.join(os.path.dirname(head_path), h["field"]), "rb").read()
    lay = {e["name"]: e for e in h["layout"]}
    n = h["nodes"]
    ids = struct.unpack_from("<%dI" % n, data, lay["node"]["offset"])
    disp = struct.unpack_from("<%dd" % (3 * n), data, lay["disp"]["offset"])
    return h, {ids[i]: disp[3 * i:3 * i + 3] for i in range(n)}


# ── 부르기 ─────────────────────────────────────────────────────────────────────────
def stage(tmp, tag, src=EX):
    d = os.path.join(tmp, tag)
    shutil.copytree(src, d)
    for junk in ("variants", "report.json"):
        p = os.path.join(d, junk)
        if os.path.isdir(p):
            shutil.rmtree(p)
    return d


def write_json(d, name, obj):
    with open(os.path.join(d, name), "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False)


def write_cfg(d, bases=("basis.json",), extra=None, report=True):
    lines = ["model: deck.k", "variables: variables.json", "candidates: candidates.json"]
    if bases:
        lines.append("bases: [%s]" % ", ".join(bases))
    lines.append("output: variants")
    if report:
        lines.append("report: report.json")
    for k, v in (extra or {}).items():
        lines.append("%s: %s" % (k, v))
    with open(os.path.join(d, "cfg.yaml"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def run(binary, d, cfg="cfg.yaml"):
    p = subprocess.run([binary, "deck_variants", cfg], capture_output=True, text=True, timeout=600, cwd=d)
    rep = None
    rp = os.path.join(d, "report.json")
    if os.path.isfile(rp):
        try:
            rep = json.load(open(rp, encoding="utf-8"))
        except ValueError:
            rep = None
    return p.returncode, p.stdout + p.stderr, rep


def fnum(text, conv=float):
    """칸 글 → 수(못 읽으면 None — 옛 판의 칸이 어긋난 카드에서 시험이 죽지 않게)"""
    try:
        return conv(text)
    except ValueError:
        return None


def kinds(rep):
    return sorted({p["kind"] for p in (rep or {}).get("problems", [])})


def decks(d):
    out = []
    for root, _, files in os.walk(os.path.join(d, "variants")):
        out += [os.path.join(root, f) for f in files if f.endswith(".k")]
    return out


def append_before_end(path, text):
    s = open(path, encoding="utf-8").read()
    i = s.rfind("*END")
    open(path, "w", encoding="utf-8", newline="\n").write(s[:i] + text + s[i:])


def refused_pre(name, rc, out, rep, d, kind):
    check(name, rc == 1 and rep is not None and rep.get("ok") is False and kind in kinds(rep) and not decks(d),
          (rc, kinds(rep), out[-600:]))


# ── 합성 덱(간격 · 품질 관문) — 상자마다 n×n×n 육면체 ─────────────────────────────────────────
def box_deck(path, boxes, share=None):
    """boxes — [(pid, x0, x1, y0, y1, z0, z1, n)] · share — 두 상자가 맞닿은 면의 절점을 나눠 쓰게(같은 좌표면 같은 번호)"""
    nodes, elems, nid, eid = {}, [], 0, 0
    key_of = {}
    for (pid, x0, x1, y0, y1, z0, z1, n) in boxes:
        ids = {}
        for k in range(n + 1):
            for j in range(n + 1):
                for i in range(n + 1):
                    xyz = (x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * j / n, z0 + (z1 - z0) * k / n)
                    kk = tuple(round(c, 9) for c in xyz)
                    if share and kk in key_of:
                        ids[(i, j, k)] = key_of[kk]
                        continue
                    nid += 1
                    nodes[nid] = xyz
                    key_of[kk] = nid
                    ids[(i, j, k)] = nid
        for k in range(n):
            for j in range(n):
                for i in range(n):
                    eid += 1
                    c = [ids[(i, j, k)], ids[(i + 1, j, k)], ids[(i + 1, j + 1, k)], ids[(i, j + 1, k)],
                         ids[(i, j, k + 1)], ids[(i + 1, j, k + 1)], ids[(i + 1, j + 1, k + 1)], ids[(i, j + 1, k + 1)]]
                    elems.append((eid, pid, c))
    pids = sorted({b[0] for b in boxes})
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("*KEYWORD\n*NODE\n")
        for i, (x, y, z) in sorted(nodes.items()):
            f.write("%8d%16.9e%16.9e%16.9e\n" % (i, x, y, z))
        f.write("*ELEMENT_SOLID\n")
        for e, p, c in elems:
            f.write("%8d%8d" % (e, p) + "".join("%8d" % x for x in c) + "\n")
        for p in pids:
            f.write("*PART\nBOX%d\n%10d%10d%10d\n" % (p, p, p, p))
            f.write("*SECTION_SOLID\n%10d%10d\n" % (p, 1))
            f.write("*MAT_ELASTIC\n%10d%10.3e%10.3e%10.3f\n" % (p, 7.85e-9, 2.1e5, 0.3))
        f.write("*END\n")
    return nodes


def gap_case(binary, tmp, tag, boxes, var, values, share=None):
    d = os.path.join(tmp, tag)
    os.makedirs(d)
    nodes = box_deck(os.path.join(d, "deck.k"), boxes, share)
    write_json(d, "variables.json", [var])
    write_json(d, "candidates.json", [{"values": {var["name"]: v}} for v in values])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    return d, nodes, rc, out, rep


def mixed_deck(path, boxes, plates):
    """솔리드 상자(boxes — box_deck 꼴) + 셸 판(plates — [(pid, x0, x1, y0, y1, z, n)] · 사각 n×n · 섹션 T 1.0). 절점은 나누지 않는다"""
    nodes, solids, shells, nid, eid = {}, [], [], 0, 0
    for (pid, x0, x1, y0, y1, z0, z1, n) in boxes:
        ids = {}
        for k in range(n + 1):
            for j in range(n + 1):
                for i in range(n + 1):
                    nid += 1
                    nodes[nid] = (x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * j / n, z0 + (z1 - z0) * k / n)
                    ids[(i, j, k)] = nid
        for k in range(n):
            for j in range(n):
                for i in range(n):
                    eid += 1
                    solids.append((eid, pid, [ids[(i, j, k)], ids[(i + 1, j, k)], ids[(i + 1, j + 1, k)], ids[(i, j + 1, k)],
                                              ids[(i, j, k + 1)], ids[(i + 1, j, k + 1)], ids[(i + 1, j + 1, k + 1)], ids[(i, j + 1, k + 1)]]))
    for (pid, x0, x1, y0, y1, z, n) in plates:
        ids = {}
        for j in range(n + 1):
            for i in range(n + 1):
                nid += 1
                nodes[nid] = (x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * j / n, z)
                ids[(i, j)] = nid
        for j in range(n):
            for i in range(n):
                eid += 1
                shells.append((eid, pid, [ids[(i, j)], ids[(i + 1, j)], ids[(i + 1, j + 1)], ids[(i, j + 1)]]))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("*KEYWORD\n*NODE\n")
        for i, (x, y, z) in sorted(nodes.items()):
            f.write("%8d%16.9e%16.9e%16.9e\n" % (i, x, y, z))
        if solids:
            f.write("*ELEMENT_SOLID\n")
            for e, p, c in solids:
                f.write("%8d%8d" % (e, p) + "".join("%8d" % x for x in c) + "\n")
        if shells:
            f.write("*ELEMENT_SHELL\n")
            for e, p, c in shells:
                f.write("%8d%8d" % (e, p) + "".join("%8d" % x for x in c) + "\n")
        for b in boxes:
            f.write("*PART\nBOX%d\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n" % (b[0], b[0], b[0], b[0], b[0], 1))
            f.write("*MAT_ELASTIC\n%10d%10.3e%10.3e%10.3f\n" % (b[0], 7.85e-9, 2.1e5, 0.3))
        for pl in plates:
            f.write("*PART\nPLATE%d\n%10d%10d%10d\n*SECTION_SHELL\n%10d%10d\n%10.3f%10.3f%10.3f%10.3f\n" % (pl[0], pl[0], pl[0], pl[0], pl[0], 2, 1, 1, 1, 1))
            f.write("*MAT_ELASTIC\n%10d%10.3e%10.3e%10.3f\n" % (pl[0], 7.85e-9, 2.1e5, 0.3))
        f.write("*END\n")
    return nodes


def make_basis(d, var, pids, disp, baseline=1.0, delta=1.0, valid=(0.0, 2.0), deck="deck.k"):
    """합성 기저 — disp {절점: (dx, dy, dz)} · 계약 §8 머리(basis.json) + 이진(node <u4 · disp <f8 · kind <u1)"""
    deck_sha = hashlib.sha256(open(os.path.join(d, deck), "rb").read()).hexdigest()
    ids = sorted(disp)
    n = len(ids)
    nb = struct.pack("<%dI" % n, *ids)
    nb += bytes((-len(nb)) % 8)
    doff = len(nb)
    b = nb + struct.pack("<%dd" % (3 * n), *[c for i in ids for c in disp[i]]) + bytes([4] * n)
    open(os.path.join(d, "basis.bin"), "wb").write(b)
    write_json(d, "basis.json", {"format": "hwax-morph-basis", "version": 1, "base_deck_sha256": deck_sha, "deck": {"sha256": deck_sha, "includes": []},
                                 "variable": var, "unit": "mm", "baseline": baseline, "delta": delta, "field": "basis.bin", "valid": list(valid),
                                 "nonlinearity": 0.0, "pids": pids, "nodes": n,
                                 "layout": [{"name": "node", "dtype": "<u4", "offset": 0, "count": n},
                                            {"name": "disp", "dtype": "<f8", "offset": doff, "shape": [n, 3], "unit": "mm"},
                                            {"name": "kind", "dtype": "<u1", "offset": doff + 24 * n, "count": n,
                                             "codes": {"0": "interior", "1": "face", "2": "edge", "3": "corner", "4": "unlabeled"}, "shared_bit": 8}],
                                 "files": [{"name": "basis.bin", "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}]})


def write_lines(path, lines):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def pid_nodes(path, pids):
    _, elems = read_deck(path)
    s = set()
    for e, (p, c) in elems.items():
        if p in pids:
            s.update(x for x in c if x)
    return s


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    tmp = tempfile.mkdtemp(prefix="dvar_")
    try:
        body(binary, tmp)
    except Exception as e:   # 시험이 죽어도 빨강으로 센다(변이 시험이 「안 잡힘」 으로 읽지 않게) — 죽은 자리 뒤의 항은 돌지 않았다
        import traceback
        traceback.print_exc()
        FAILS.append("CRASH %s: %s" % (type(e).__name__, e))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d FAIL" % len(FAILS) if FAILS else "\nALL PASS")
    for f in FAILS:
        print("FAIL: " + f)
    return 1 if FAILS else 0


def body(binary, tmp):
    base_nodes, base_elems = read_deck(os.path.join(EX, "deck.k"))
    head, field = read_field(os.path.join(EX, "basis.json"))
    vars0 = json.load(open(os.path.join(EX, "variables.json"), encoding="utf-8"))

    print("A K4 — 기저 하나 × 다섯 값(+ 셸 두께) → 덱 다섯")
    d = stage(tmp, "a")
    cands = json.load(open(os.path.join(d, "candidates.json"), encoding="utf-8"))
    write_cfg(d)
    rc, out, rep = run(binary, d)
    check("A-1 rc 0 · 보고 ok · built 5", rc == 0 and rep and rep["ok"] and rep["counts"] == {"built": 5, "existing": 0, "refused": 0}, (rc, out[-800:]))
    if not rep:
        return
    key = rep["batch_key"]
    folder = os.path.join(d, "variants", key)
    want = [py_id(py_norm(vars0, c["values"])) for c in cands]
    got = [c["fingerprint"] for c in rep["candidates"]]
    check("A-2 파일 이름 = pyKooCAE 값 지문(사본 셈)", got == want and all(os.path.isfile(os.path.join(folder, w + ".k")) for w in want), (got, want))
    ok_ids = ok_pos = ok_t = ok_q = ok_nl = True
    detail = ""
    for c, w in zip(cands, want):
        p = os.path.join(folder, w + ".k")
        if not os.path.isfile(p):
            ok_ids = False
            continue
        nodes, elems = read_deck(p)
        if set(nodes) != set(base_nodes) or elems != base_elems:
            ok_ids = False
            detail = "번호 · 연결 " + w
        s = (c["values"]["rib_t"] - 1.0) / 0.06
        for nid, xyz in base_nodes.items():
            dv = field.get(nid, (0.0, 0.0, 0.0))
            exp = tuple(xyz[k] + s * dv[k] for k in range(3))
            if max(abs(nodes[nid][k] - exp[k]) for k in range(3)) > 1e-6:
                ok_pos = False
                detail = "자리 %s 절점 %d %s ≠ %s" % (w, nid, nodes[nid], exp)
                break
        t = section_t(p, 4)
        if t is None or any(abs(float(x) - c["values"]["can_t"]) > 1e-12 for x in t):
            ok_t = False
            detail = "두께 %s %s" % (w, t)
    for row in rep["candidates"]:
        q = row.get("quality") or {}
        if q.get("inverted") != 0 or q.get("flipped") != 0 or q.get("checked", 0) <= 0:
            ok_q = False
        if row.get("nonlinearity") != {"rib_t": head["nonlinearity"]}:
            ok_nl = False
    check("A-3 절점 번호 집합 · 요소(번호 · PID · 절점)가 기준과 같다", ok_ids, detail)
    check("A-4 좌표 = 덱 + (값 − 1.0)/0.06 × 변위장 · 나머지 절점 그대로", ok_pos, detail)
    check("A-5 셸 두께 — SECID 4 의 T1 ~ T4 = can_t", ok_t, detail)
    check("A-6 품질 관문 — 닿는 요소를 재고 뒤집힘 0 · 셸 법선 0", ok_q, [r.get("quality") for r in rep["candidates"]])
    check("A-7 후보마다 nonlinearity 값을 싣는다(결정 12-19 — 거절 · 경고 없음)", ok_nl and not rep["warnings"], [r.get("nonlinearity") for r in rep["candidates"]])
    shas = {r["fingerprint"]: r["sha256"] for r in rep["candidates"]}
    check("A-8 보고의 sha256 = 산출 파일의 sha256",
          all(hashlib.sha256(open(os.path.join(folder, f + ".k"), "rb").read()).hexdigest() == s for f, s in shas.items()))
    rc2, out2, rep2 = run(binary, d)
    check("A-9 같은 값 다시 부르면 새로 0(existing 5 · sha 같다)",
          rc2 == 0 and rep2 and rep2["counts"] == {"built": 0, "existing": 5, "refused": 0} and
          all(r["sha256"] == shas[r["fingerprint"]] for r in rep2["candidates"]), (rc2, out2[-500:]))
    # 기준값(1.0 · 0.4) — 절점은 그대로
    d0 = stage(tmp, "a0")
    write_json(d0, "candidates.json", [{"values": {"rib_t": 1.0, "can_t": 0.4}}])
    write_cfg(d0)
    rc, out, rep0 = run(binary, d0)
    nodes0 = read_deck(decks(d0)[0])[0] if decks(d0) else {}
    check("A-10 기준값이면 절점 자리가 기준 그대로 · nodes_moved 0", rc == 0 and nodes0 == base_nodes and rep0["candidates"][0]["nodes_moved"] == 0, out[-400:])
    check("A-11 같은 덱 · 같은 정의면 같은 일괄 열쇠", rep0 and rep0["batch_key"] == key)

    print("B valid 밖 · 경계 밖 — 그 후보만 거절")
    d = stage(tmp, "b")
    v = json.loads(json.dumps(vars0))
    v[0]["bounds"] = [0.5, 2.5]
    write_json(d, "variables.json", v)
    write_json(d, "candidates.json", [{"values": {"rib_t": 0.6, "can_t": 0.4}}, {"values": {"rib_t": 1.2, "can_t": 0.4}},
                                      {"values": {"rib_t": 2.6, "can_t": 0.4}}, {"values": {"rib_t": 1.2, "can_t": 0.4}, "id": "given"}])
    write_cfg(d)
    rc, out, rep = run(binary, d)
    st = [r["state"] for r in (rep or {}).get("candidates", [])]
    check("B-1 valid 밖(0.6) 거절 · 안(1.2) 지음 · 경계 밖(2.6) 거절 · 같은 값 둘째는 existing · rc 1",
          rc == 1 and st == ["refused", "built", "refused", "existing"] and "valid" in rep["candidates"][0]["why"] and len(decks(d)) == 1, (rc, st, out[-600:]))
    check("B-2 준 id 는 그대로 되돌려 준다 · 일괄 열쇠는 정의가 바뀌면 바뀐다", rep and rep["candidates"][3]["id"] == "given" and rep["batch_key"] != key)

    print("C 사전 검사 — 걸리면 덱 없음 · rc 1 · 보고")
    d = stage(tmp, "c1")
    write_cfg(d, extra={"outptu": "x"})
    rc, out, rep = run(binary, d)
    check("C-1 모르는 키 → rc 1 · 아무것도 쓰지 않음", rc == 1 and "모르는 키" in out and not decks(d), out[-300:])
    d = stage(tmp, "c2")
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("C-2 morph_basis 변수에 기저가 없다 → basis_missing", rc, out, rep, d, "basis_missing")
    d = stage(tmp, "c3")
    write_json(d, "variables.json", [vars0[1]])
    write_json(d, "candidates.json", [{"values": {"can_t": 0.5}}])
    write_cfg(d)
    rc, out, rep = run(binary, d)
    refused_pre("C-3 쓰지 않는 기저 → basis_unused", rc, out, rep, d, "basis_unused")
    d = stage(tmp, "c4")
    b = bytearray(open(os.path.join(d, "basis_rib_t.bin"), "rb").read())
    b[800] ^= 1
    open(os.path.join(d, "basis_rib_t.bin"), "wb").write(bytes(b))
    write_cfg(d)
    rc, out, rep = run(binary, d)
    refused_pre("C-4 변위장 바이트가 머리의 files 와 다르다 → basis_sha", rc, out, rep, d, "basis_sha")
    d = stage(tmp, "c5")
    append_before_end(os.path.join(d, "deck.k"), "$ 바뀐 덱\n")
    write_cfg(d)
    rc, out, rep = run(binary, d)
    refused_pre("C-5 기저의 base_deck_sha256 이 이 덱이 아니다 → basis_deck_sha", rc, out, rep, d, "basis_deck_sha")
    d = stage(tmp, "c6")
    h = json.load(open(os.path.join(d, "basis.json"), encoding="utf-8"))
    h["pids"] = [4]
    json.dump(h, open(os.path.join(d, "basis.json"), "w", encoding="utf-8"), ensure_ascii=False)
    write_cfg(d)
    rc, out, rep = run(binary, d)
    refused_pre("C-6 기저가 pids 밖 절점을 옮긴다 → basis_outside_pids(결정 7)", rc, out, rep, d, "basis_outside_pids")
    d = stage(tmp, "c7")
    write_json(d, "variables.json", [vars0[0], {"name": "c", "kind": "cad_op", "bounds": [0, 1]}])
    write_cfg(d)
    rc, out, rep = run(binary, d)
    refused_pre("C-7 cad_op 변수 → variables_schema", rc, out, rep, d, "variables_schema")
    d = stage(tmp, "c8")
    write_json(d, "variables.json", [vars0[0], {"name": "t2", "param": "shell_t", "target": "pid:2", "bounds": [0.3, 0.8]},
                                     {"name": "t9", "param": "shell_t", "target": "pid:99", "bounds": [0.3, 0.8]}])
    write_json(d, "candidates.json", [{"values": {"rib_t": 1.2, "t2": 0.5, "t9": 0.5}}])
    write_cfg(d)
    rc, out, rep = run(binary, d)
    check("C-8 솔리드 PID 의 셸 두께 · 없는 PID → 둘 다 말하고 거절", rc == 1 and {"shell_t_not_shell", "target_missing"} <= set(kinds(rep)) and not decks(d), (kinds(rep), out[-500:]))

    print("D 셸 두께 — 나눠 쓰는 섹션은 대상만 사본(G2) · 요소 두께 카드 거절 · 고르지 않은 두께 거절")
    d = stage(tmp, "d1")
    append_before_end(os.path.join(d, "deck.k"), "*PART\nEXTRA_SHELL#9\n         9         4         4\n")
    write_json(d, "variables.json", [vars0[1]])   # 덱을 바꿨으니 기저(그 덱의 지문)는 뺀다
    write_json(d, "candidates.json", [{"values": {"can_t": 0.55}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    p = decks(d)[0] if decks(d) else None
    check("D-1 PID 4 는 새 SECID 9(사본 · T = 0.55) · SECID 4 는 0.4 그대로 · PID 9 는 SECID 4",
          rc == 0 and p and part_secid(p, 4) == 9 and part_secid(p, 9) == 4 and section_t(p, 4) == ["0.4"] * 4 and
          section_t(p, 9) is not None and all(abs(float(x) - 0.55) < 1e-12 for x in section_t(p, 9)), (rc, p and (part_secid(p, 4), section_t(p, 9)), out[-500:]))
    d = stage(tmp, "d2")
    append_before_end(os.path.join(d, "deck.k"), "*ELEMENT_SHELL_THICKNESS\n 9999001       4    2702    2705    2710    2698\n       0.5       0.5       0.5       0.5\n")
    write_json(d, "variables.json", [vars0[1]])
    write_json(d, "candidates.json", [{"values": {"can_t": 0.5}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("D-2 요소 두께 카드가 있는 PID → shell_t_element_thickness", rc, out, rep, d, "shell_t_element_thickness")
    d = stage(tmp, "d3")
    s = open(os.path.join(d, "deck.k"), encoding="utf-8").read().replace("       0.4       0.4       0.4       0.4", "       0.4       0.4       0.5       0.4")
    open(os.path.join(d, "deck.k"), "w", encoding="utf-8", newline="\n").write(s)
    write_json(d, "variables.json", [vars0[1]])
    write_json(d, "candidates.json", [{"values": {"can_t": 0.5}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("D-3 T1 ~ T4 가 고르지 않다 → shell_t_nonuniform", rc, out, rep, d, "shell_t_nonuniform")
    d = stage(tmp, "d4")
    write_json(d, "variables.json", [{"name": "s4", "param": "shell_t", "target": "section:id:4", "bounds": [0.3, 0.8]}])
    write_json(d, "candidates.json", [{"values": {"s4": 0.7}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    p = decks(d)[0] if decks(d) else None
    check("D-4 section:id:4 대상 — 그 섹션을 제자리에서(T1 ~ T4 = 0.7) · 사본 없음", rc == 0 and p and part_secid(p, 4) == 4 and
          all(abs(float(x) - 0.7) < 1e-12 for x in section_t(p, 4)), (rc, out[-400:]))

    print("E 접촉 FS — ID · 제목 지목 · 특수 FS · 묶는 접촉 거절")
    contact = ("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID\n$#     cid                                                                 heading\n"
               "         7BAT_TO_HOUSING\n$#    ssid      msid     sstyp     mstyp\n         6         1         3         3\n"
               "$#      fs        fd        dc        vc       vdc    penchk        bt        dt\n%s\n"
               "$#     sfs       sfm       sst       mst      sfst      sfmt       fsf       vsf\n\n")
    for tag, target, fsline, val, expect in (("e1", "contact:id:7", "       0.1       0.0", 0.3, "ok"),
                                              ("e2", "contact:title:BAT_TO_HOUSING", "       0.1       0.0", 0.25, "ok"),
                                              ("e3", "contact:id:7", "      -1.0       0.0", 0.3, "friction_special"),
                                              ("e4", "contact:id:8", "       0.1       0.0", 0.3, "target_missing")):
        d = stage(tmp, tag)
        append_before_end(os.path.join(d, "deck.k"), contact % fsline)
        write_json(d, "variables.json", [{"name": "fs", "param": "friction", "target": target, "bounds": [0.0, 1.0]}])
        write_json(d, "candidates.json", [{"values": {"fs": val}}])
        write_cfg(d, bases=())
        rc, out, rep = run(binary, d)
        if expect == "ok":
            p = decks(d)[0] if decks(d) else None
            card2 = None
            if p:
                b = blocks(p, "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID")
                card2 = b[0][2] if b and len(b[0]) > 2 else None
            check("E-%s %s → FS %s(Card 2 첫 칸) · 다른 칸 그대로" % (tag[1:], target, val),
                  rc == 0 and card2 is not None and abs(float(card2[:10]) - val) < 1e-12 and card2[10:20] == "       0.0", (rc, card2, out[-400:]))
        else:
            refused_pre("E-%s %s → %s" % (tag[1:], target, expect), rc, out, rep, d, expect)
    d = stage(tmp, "e5")
    append_before_end(os.path.join(d, "deck.k"), (contact % "       0.1       0.0").replace("AUTOMATIC_SURFACE_TO_SURFACE_ID", "TIED_SURFACE_TO_SURFACE_ID"))
    write_json(d, "variables.json", [{"name": "fs", "param": "friction", "target": "contact:id:7", "bounds": [0.0, 1.0]}])
    write_json(d, "candidates.json", [{"values": {"fs": 0.3}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("E-5 묶는 접촉(TIED) → friction_tied", rc, out, rep, d, "friction_tied")

    print("F 질량 — *ELEMENT_MASS_PART 한 장 · 0 이면 카드 없음 · 같은 PID 카드가 있으면 거절")
    d = stage(tmp, "f1")
    write_json(d, "variables.json", [{"name": "m6", "param": "add_mass", "target": "pid:6", "bounds": [0.0, 1e-3]}])
    write_json(d, "candidates.json", [{"values": {"m6": 2e-6}}, {"values": {"m6": 0}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    rows = (rep or {}).get("candidates", [])
    m1 = blocks(os.path.join(d, "variants", rep["batch_key"], rows[0]["file"]), "*ELEMENT_MASS_PART") if rows and rows[0]["state"] == "built" else []
    m0 = blocks(os.path.join(d, "variants", rep["batch_key"], rows[1]["file"]), "*ELEMENT_MASS_PART") if len(rows) > 1 and rows[1]["state"] == "built" else None
    # 칸은 설명서 꼴 ID(I8) ADDMASS(F16)(Vol_I 160135-160207 · ElementCardLayout 정본 — 사용자 결정 12-19 D1)
    check("F-1 PID 6 ADDMASS 2e-6 한 장(I8 · F16 칸) · 0 이면 카드 없음",
          rc == 0 and len(m1) == 1 and fnum(m1[0][0][:8], int) == 6 and fnum(m1[0][0][8:24]) is not None and abs(fnum(m1[0][0][8:24]) - 2e-6) < 1e-12 and m0 == [],
          (rc, m1, m0, out[-400:]))
    d = stage(tmp, "f2")
    append_before_end(os.path.join(d, "deck.k"), "*ELEMENT_MASS_PART\n%8d%16s\n" % (6, "1.0e-6"))
    write_json(d, "variables.json", [{"name": "m6", "param": "add_mass", "target": "pid:6", "bounds": [0.0, 1e-3]}])
    write_json(d, "candidates.json", [{"values": {"m6": 2e-6}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("F-2 PID 6 에 질량 카드가 이미 있다 → add_mass_existing(Vol_I — 마지막만 쓴다)", rc, out, rep, d, "add_mass_existing")

    print("G 옮김 · 회전 — 대상 PID 의 절점 전부(follow) · 나머지 그대로")
    d = stage(tmp, "g1")
    write_json(d, "variables.json", [{"name": "mv", "param": "move", "target": "pids:6", "direction": [0, 0, 2], "bounds": [-2, 2]},
                                     {"name": "rt", "param": "rotate", "target": "pid:7", "axis": [0, 0, 1], "pivot": [0, 0, 0], "bounds": [-180, 180]}])
    write_json(d, "candidates.json", [{"values": {"mv": 1.5, "rt": 90}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    p = decks(d)[0] if decks(d) else None
    ok = rc == 0 and p is not None
    if ok:
        nodes = read_deck(p)[0]
        n6, n7 = pid_nodes(p, {6}), pid_nodes(p, {7})
        for nid, (x, y, z) in base_nodes.items():
            if nid in n6:
                e = (x, y, z + 1.5)
            elif nid in n7:
                e = (-y, x, z)
            else:
                e = (x, y, z)
            if max(abs(nodes[nid][k] - e[k]) for k in range(3)) > 1e-6:
                ok = False
                break
        ok = ok and not (n6 & n7)
    check("G-1 PID 6 은 z + 1.5(방향은 단위로) · PID 7 은 z 축 90° · 나머지 그대로", ok, out[-500:])

    print("H 간격 목표 · 맞대기(결정 12-15) — 방향으로 재어 옮길 거리를 구한다")
    gv = {"name": "g", "param": "gap", "target": "pid:1", "other": "pid:2", "direction": [0, 0, 1], "bounds": [0, 10]}
    A = (1, 0, 1, 0, 1, 0, 1, 2)
    B = (2, 0, 1, 0, 1, 3, 4, 2)
    d, nodes, rc, out, rep = gap_case(binary, tmp, "h1", [A, B], gv, [0.5, 0.0])
    ok = rc == 0 and rep and len(decks(d)) == 2
    if ok:
        for row, shift in zip(rep["candidates"], (1.5, 2.0)):
            got = read_deck(os.path.join(d, "variants", rep["batch_key"], row["file"]))[0]
            a = pid_nodes(os.path.join(d, "deck.k"), {1})
            for nid, (x, y, z) in nodes.items():
                e = (x, y, z + shift) if nid in a else (x, y, z)
                if max(abs(got[nid][k] - e[k]) for k in range(3)) > 1e-6:
                    ok = False
    check("H-1 간격 2 → 0.5(A 를 +1.5) · 맞대기 0(+2.0) · B 그대로", ok, (rc, out[-600:]))
    # 앞에 절점을 옮기는 것이 없으면 지금 간격의 잴 수 없음은 어느 값이든 같다 — 사전 검사(사용자 결정 12-19 D14)
    d, nodes, rc, out, rep = gap_case(binary, tmp, "h2", [(1, 5, 6, 5, 6, 0, 1, 1), B], gv, [0.5])
    refused_pre("H-2 그 방향으로 마주 보지 않는다 → 사전 검사 gap_not_facing", rc, out, rep, d, "gap_not_facing")
    d, nodes, rc, out, rep = gap_case(binary, tmp, "h3", [(1, 0, 1, 0, 1, 0, 1, 2), (2, 0.25, 0.75, 0.25, 0.75, 0.5, 1.5, 1)], gv, [0.5])
    refused_pre("H-3 이미 서로 파고든다 → 사전 검사 gap_pierced", rc, out, rep, d, "gap_pierced")
    # 앞선 옮김이 있으면 후보마다 잰다 — 같은 꼴이 그 후보 거절로
    d = os.path.join(tmp, "h3b")
    os.makedirs(d)
    box_deck(os.path.join(d, "deck.k"), [(1, 0, 1, 0, 1, 0, 1, 2), (2, 0.25, 0.75, 0.25, 0.75, 0.5, 1.5, 1)])
    write_json(d, "variables.json", [{"name": "m0", "param": "move", "target": "pid:2", "direction": [1, 0, 0], "bounds": [0, 1]}, gv])
    write_json(d, "candidates.json", [{"values": {"m0": 0.0, "g": 0.5}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    check("H-3b 앞선 옮김(0)이 있는 같은 꼴 → 그 후보 거절(파고든다)", rc == 1 and rep and rep["candidates"] and "파고든다" in (rep["candidates"][0]["why"] or ""), (rc, out[-400:]))
    # 감싼 상대 — 아래 상자도 PID 2 · 목표가 크면 뒤 벽에 닿는다
    d, nodes, rc, out, rep = gap_case(binary, tmp, "h4", [A, B, (2, 0, 1, 0, 1, -3, -2, 1)], gv, [1.0, 5.0])
    st = [r["state"] for r in (rep or {}).get("candidates", [])]
    check("H-4 감싼 상대 — 간격 1 은 짓고 간격 5 는 뒤 벽에 닿아 거절", st == ["built", "refused"], (st, out[-500:]))
    # 모서리끼리만 겹치는 두 막대(꼭짓점은 서로의 면 위에 없다)
    d, nodes, rc, out, rep = gap_case(binary, tmp, "h5", [(1, -5, 5, -0.1, 0.1, 0, 0.2, 1), (2, -0.1, 0.1, -5, 5, 1, 1.2, 1)], gv, [0.3])
    ok = rc == 0 and rep and len(decks(d)) == 1
    if ok:
        got = read_deck(decks(d)[0])[0]
        a = pid_nodes(os.path.join(d, "deck.k"), {1})
        ok = all(abs(got[n][2] - (nodes[n][2] + 0.5)) < 1e-6 for n in a)
    check("H-5 모서리끼리만 마주 보는 두 막대 — 간격 0.8 → 0.3(+0.5)", ok, (rc, out[-500:]))

    print("I 품질 관문 — 이웃과 나눠 쓴 절점(follow)이 이웃을 뒤집으면 그 후보 거절")
    mv = {"name": "mv", "param": "move", "target": "pid:2", "direction": [0, 0, 1], "bounds": [-5, 5]}
    d, nodes, rc, out, rep = gap_case(binary, tmp, "i1", [(1, 0, 1, 0, 1, 0, 1, 2), (2, 0, 1, 0, 1, 1, 2, 2)], mv, [0.2, -1.5], share=True)
    st = [r["state"] for r in (rep or {}).get("candidates", [])]
    why = rep["candidates"][1]["why"] if rep and len(rep["candidates"]) > 1 else ""
    ch = rep["candidates"][0]["changes"] if rep else []
    check("I-1 +0.2 는 짓고(이웃 늘어남 · follow 를 말한다) −1.5 는 이웃 솔리드가 뒤집혀 거절", st == ["built", "refused"] and "뒤집힌 솔리드" in why and
          any("follow" in c for c in ch), (st, why, ch, out[-500:]))
    # I-2 min_ratio 0.2 문턱(사용자 결정 12-19) — 이웃 층(두께 0.5)을 0.15 로 누르면 몫 0.3(짓는다) · 0.08 로 누르면 몫 0.16(거절) · 보고 min_ratio 는 그 몫
    d, nodes, rc, out, rep = gap_case(binary, tmp, "i2", [(1, 0, 1, 0, 1, 0, 1, 2), (2, 0, 1, 0, 1, 1, 2, 2)], mv, [-0.35, -0.42], share=True)
    rows = (rep or {}).get("candidates", [])
    st = [r["state"] for r in rows]
    mr = rows[0]["quality"]["min_ratio"] if rows and rows[0]["quality"] else None
    why = rows[1]["why"] if len(rows) > 1 else ""
    check("I-2 min_ratio — 몫 0.3 은 짓고(보고 min_ratio 0.3) 몫 0.16 은 거절(뒤집힘은 아니다 · 0.2 아래)",
          st == ["built", "refused"] and mr is not None and abs(mr - 0.3) < 1e-9 and "min_ratio" in why and "뒤집힌" not in why, (st, mr, why))
    # I-3 · I-4 0 에 붙은 모서리 사면체는 몫 셈에서 건넌다(사용자 결정 12-19 물음 5 — 앞 부피가 그 요소의 가장 큰 모서리 부피의 1e-9 배 안) — 말뭉치 fillet_result 의
    # 섞인 부호 요소 셋은 한 모서리가 −2.78e-17(같은 평면 네 점의 잡음)이라 평행 이동 · 고른 눌림만으로 몫 −0 · −1 · −2 로 거절이었다
    def fillet_case(tag, var, values):
        d = os.path.join(tmp, tag)
        os.makedirs(d)
        shutil.copyfile(os.path.join(REPO, "tests", "fillet", "fillet_result.k"), os.path.join(d, "deck.k"))
        write_json(d, "variables.json", [var])
        write_json(d, "candidates.json", [{"values": {var["name"]: x}} for x in values])
        write_cfg(d, bases=())
        rc, out, rep = run(binary, d)
        rows = (rep or {}).get("candidates", [])
        return rc, [r["state"] for r in rows], [(r["quality"] or {}).get("min_ratio") for r in rows], [(r["quality"] or {}).get("inverted") for r in rows], out
    rc, st, mr, inv, out = fillet_case("i3", {"name": "mv", "param": "move", "target": "pid:1", "direction": [0, 0, 1], "bounds": [-1, 1]}, [0.1])
    check("I-3 0 에 붙은 모서리가 있는 솔리드 덱의 평행 이동 → 짓는다(min_ratio 1)",
          rc == 0 and st == ["built"] and mr[0] is not None and abs(mr[0] - 1.0) < 1e-9 and inv == [0], (rc, st, mr, inv, out[-400:]))
    sqf = {"name": "ez", "param": "op", "op": {"type": "squeeze", "target_pid": 1, "eps_x": 0.0, "eps_y": 0.0, "eps_z": 0.0},
           "field": "eps_z", "material": {"E": 210000.0, "nu": 0.3}, "bounds": [-0.05, 0.0]}
    rc, st, mr, inv, out = fillet_case("i4", sqf, [-0.01, -0.05])
    check("I-4 같은 덱을 고르게 눌러도(변형 · eps_z −0.01 · −0.05) 짓는다 — 몫은 1 + eps_z",
          rc == 0 and st == ["built", "built"] and None not in mr and abs(mr[0] - 0.99) < 1e-6 and abs(mr[1] - 0.95) < 1e-6 and inv == [0, 0],
          (rc, st, mr, inv, out[-400:]))

    print("J 재질 고르기(mat) — 대상 파트만 새 MID 의 번들 DB 재질(matdb 엔진)")
    d = stage(tmp, "j1")
    write_json(d, "variables.json", [{"name": "m4", "param": "mat", "target": "pid:4", "choices": ["Mobile.STS304", "tpu"]}])
    write_json(d, "candidates.json", [{"values": {"m4": "Mobile.STS304"}}, {"values": {"m4": "tpu"}}])
    write_cfg(d, bases=())
    shutil.copytree(os.path.join(REPO, "materials"), os.path.join(d, "materials"))   # 번들 DB — 작업 폴더 materials/(matdb 와 같은 자리)
    rc, out, rep = run(binary, d)
    ok = rc == 0 and rep and rep["counts"]["built"] == 2
    detail = out[-600:]
    if ok:
        for row, name in zip(rep["candidates"], ("Mobile.STS304", "TPU")):
            p = os.path.join(d, "variants", rep["batch_key"], row["file"])
            mids = {}
            for b in blocks(p, "*PART"):
                rows = [r for r in b if r.strip()]
                if len(rows) >= 2:
                    mids[int(rows[1][:10])] = int(rows[1][20:30])
            titles = set()
            for kw in ("*MAT_ELASTIC_TITLE", "*MAT_ELASTIC"):
                for b in blocks(p, kw):
                    if kw.endswith("_TITLE") and len(b) >= 2 and b[1][:10].strip() and int(b[1][:10]) == mids.get(4):
                        titles.add(b[0].strip())
            others = all(mids.get(q) == q for q in (1, 2, 3, 5, 6, 7, 8))
            nodes, elems = read_deck(p)
            if not (mids.get(4) == 9 and name in titles and others and set(nodes) == set(base_nodes) and elems == base_elems):
                ok = False
                detail = (name, mids, titles)
    check("J-1 PID 4 → 새 MID 9 · 그 MID 는 DB 재질(이름 대소문자 무시) · 다른 파트 MID 그대로 · 번호 그대로", ok, detail)
    d = stage(tmp, "j2")
    write_json(d, "variables.json", [{"name": "m4", "param": "mat", "target": "pid:4", "choices": ["Mobile.STS304", "NOT_A_MATERIAL"]}])
    write_json(d, "candidates.json", [{"values": {"m4": "Mobile.STS304"}}])
    write_cfg(d, bases=())
    shutil.copytree(os.path.join(REPO, "materials"), os.path.join(d, "materials"))
    rc, out, rep = run(binary, d)
    refused_pre("J-2 DB 에 없는 이름 → mat_unknown", rc, out, rep, d, "mat_unknown")

    print("K op 칸 — 번호가 그대로인 처리 하나의 수 칸(squeeze eps_z) · 번호가 바뀌는 처리 · 모르는 칸은 거절")
    sq = {"name": "ez", "param": "op", "op": {"type": "squeeze", "target_pid": 1, "eps_x": 0.0, "eps_y": 0.0, "eps_z": 0.0},
          "field": "eps_z", "material": {"E": 210000.0, "nu": 0.3}, "bounds": [-0.05, 0.0]}
    d, nodes, rc, out, rep = gap_case(binary, tmp, "k1", [(1, 0, 1, 0, 1, 0, 1, 2)], sq, [-0.02, -0.04])
    ok = rc == 0 and rep and rep["counts"]["built"] == 2
    if ok:
        zs = []
        for row in rep["candidates"]:
            p = os.path.join(d, "variants", rep["batch_key"], row["file"])
            got, el = read_deck(p)
            txt = open(p, encoding="utf-8").read()
            ok = ok and set(got) == set(nodes) and len(el) == 8 and "*INITIAL_STRESS_SOLID" in txt and row["nodes_moved"] > 0
            zs.append(max(c[2] for c in got.values()) - min(c[2] for c in got.values()))
        ok = ok and len(zs) == 2 and zs[0] > zs[1] and abs(zs[0] - 1.0) > 1e-6
    check("K-1 squeeze eps_z −0.02 · −0.04 → 덱 둘(번호 그대로 · 초기응력은 덱 안 · 높이가 차례로 준다)", ok, out[-600:])
    # K-1b 파트 여럿 — 보고의 옮긴 절점 · 최대 변위 · min_ratio 는 옮기기 전 자리가 기준이다(assemble 은 처리마다 메시에 옮긴 자리를 적는다 — 후보 덱은 아니다)
    sq2 = dict(sq, op={"type": "squeeze", "target_pids": [1, 2], "eps_x": 0.0, "eps_y": 0.0, "eps_z": 0.0})
    d, nodes, rc, out, rep = gap_case(binary, tmp, "k1b", [(1, 0, 1, 0, 1, 0, 1, 2), (2, 0, 1, 0, 1, 2, 3, 2)], sq2, [-0.04])
    row = rep["candidates"][0] if rc == 0 and rep and rep["counts"]["built"] == 1 else None
    far = -1.0
    if row:
        got, _ = read_deck(os.path.join(d, "variants", rep["batch_key"], row["file"]))
        far = max(sum((a - b) ** 2 for a, b in zip(got[n], nodes[n])) ** 0.5 for n in nodes)
    check("K-1b 파트 둘을 누른다 — 옮긴 절점 · 최대 변위 · min_ratio 가 옮기기 전 자리와 견준 값이다", row is not None and row["nodes_moved"] > 0 and
          far > 1e-3 and abs(row["max_disp"] - far) < 1e-6 and row["quality"]["min_ratio"] < 0.99, (row, far, out[-400:]))
    bad1 = dict(sq, op={"type": "refine", "target_pid": 1}, field="ratio", bounds=[2, 3], integer=True)
    d, nodes, rc, out, rep = gap_case(binary, tmp, "k2", [(1, 0, 1, 0, 1, 0, 1, 2)], bad1, [2])
    refused_pre("K-2 번호가 바뀌는 처리(refine) → op_refused(계약 §7 목록)", rc, out, rep, d, "op_refused")
    check("K-2b 그 까닭은 「메시 번호가 바뀐다」", rep is not None and any("번호가 바뀐다" in p["detail"] for p in rep.get("problems", [])), (rep or {}).get("problems"))
    bad2 = dict(sq, op={"type": "squeeze", "target_pid": 1, "eps_x": 0.0, "eps_y": 0.0, "eps_z": 0.0, "eps_zz": 1.0})
    d, nodes, rc, out, rep = gap_case(binary, tmp, "k3", [(1, 0, 1, 0, 1, 0, 1, 2)], bad2, [-0.02])
    refused_pre("K-3 op 의 모르는 칸(eps_zz) → op_refused(assemble 은 경고만 — 오타가 값 없이 지나간다)", rc, out, rep, d, "op_refused")

    print("L 덱 꼴 — CRLF · 말미 개행 없음 · BOM · LONG=Y(기저 없이 셸 두께 · 옮김)")
    tv = [{"name": "t4", "param": "shell_t", "target": "pid:4", "bounds": [0.1, 1.0]},
          {"name": "mv", "param": "move", "target": "pid:6", "direction": [0, 0, 1], "bounds": [-1, 1]}]
    raw = open(os.path.join(EX, "deck.k"), "rb").read()
    for tag, data, what in (("l1", raw.replace(b"\n", b"\r\n"), "CRLF"), ("l2", raw.rstrip(b"\n"), "말미 개행 없음"),
                            ("l3", b"\xef\xbb\xbf" + raw, "BOM")):
        d = stage(tmp, tag)
        open(os.path.join(d, "deck.k"), "wb").write(data)
        write_json(d, "variables.json", tv)
        write_json(d, "candidates.json", [{"values": {"t4": 0.6, "mv": 0.5}}])
        write_cfg(d, bases=())
        rc, out, rep = run(binary, d)
        p = decks(d)[0] if decks(d) else None
        ok = rc == 0 and p is not None
        if ok:
            b = open(p, "rb").read()
            if what == "CRLF":
                ok = b.count(b"\r\n") == b.count(b"\n") and b.endswith(b"\r\n")
            elif what == "말미 개행 없음":
                ok = not b.endswith(b"\n") and b"\r" not in b
            else:
                ok = not b.startswith(b"\xef\xbb\xbf")
            ok = ok and abs(float(section_t(p, 4)[0]) - 0.6) < 1e-12
        check("L-%s %s 덱 → rc 0 · 개행 · 머리 꼴 그대로(BOM 은 싣지 않는다) · 두께 0.6" % (tag[1:], what), ok, (rc, out[-400:]))
    sys.path.insert(0, HERE)
    import test_long_readers as TL   # 표준 덱을 LONG=Y 로(칸마다 20 칸)
    d = stage(tmp, "l4")
    open(os.path.join(d, "deck.k"), "w", encoding="utf-8", newline="\n").write(TL.to_long(raw.decode("utf-8")))
    write_json(d, "variables.json", tv)
    write_json(d, "candidates.json", [{"values": {"t4": 0.6, "mv": 0.5}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    p = decks(d)[0] if decks(d) else None
    ok = rc == 0 and p is not None
    if ok:
        t4 = None
        for b in blocks(p, "*SECTION_SHELL_TITLE"):
            if len(b) >= 3 and b[1][:20].strip() == "4":
                t4 = [b[2][i:i + 20].strip() for i in range(0, 80, 20)]
        nodes = {}
        kw = None
        for ln in open(p, encoding="utf-8"):
            if ln.startswith("*"):
                kw = ln.strip().upper()
                continue
            if kw == "*NODE" and not ln.startswith("$") and ln.strip():
                nodes[int(ln[0:20])] = float(ln[60:80])
        n6 = pid_nodes(os.path.join(EX, "deck.k"), {6})
        ok = t4 is not None and all(abs(float(x) - 0.6) < 1e-12 for x in t4) and \
            all(abs(nodes[n] - (base_nodes[n][2] + (0.5 if n in n6 else 0.0))) < 1e-6 for n in base_nodes)
    check("L-4 LONG=Y 덱 → rc 0 · 20 칸 셸 두께 T1 ~ T4 = 0.6 · PID 6 은 z + 0.5", ok, (rc, out[-400:]))

    print("N 적대적 검토(12-19) 고침 — 결함마다 하나")
    # N-1 mat — 다른 파트(*PART_CONTACT · *PART_INERTIA)가 쓰는 재질은 지우지 않는다(#1)
    d = stage(tmp, "n1")
    append_before_end(os.path.join(d, "deck.k"), "*PART_CONTACT\nCONTACT_USER#9\n         9         1         4\n         0.0       0.0\n"
                                                 "*MAT_ELASTIC_TITLE\nUNUSED_MAT\n        99   7.8e-09  210000.0       0.3\n")
    write_json(d, "variables.json", [{"name": "m4", "param": "mat", "target": "pid:4", "choices": ["Mobile.STS304", "TPU"]}])
    write_json(d, "candidates.json", [{"values": {"m4": "TPU"}}])
    write_cfg(d, bases=())
    shutil.copytree(os.path.join(REPO, "materials"), os.path.join(d, "materials"))
    rc, out, rep = run(binary, d)
    p = decks(d)[0] if decks(d) else None
    mids = set()
    if p:
        for kw in ("*MAT_ELASTIC_TITLE", "*MAT_ELASTIC"):
            for b in blocks(p, kw):
                rows = b[1:] if kw.endswith("_TITLE") else b
                if rows and rows[0][:10].strip():
                    mids.add(int(rows[0][:10]))
    check("N-1 mat — PID 4 는 새 MID · 옛 MID 4 는 *PART_CONTACT 가 써서 남는다 · 아무도 안 쓰던 MID 99 도 그대로(지우는 고아는 대상의 옛 MID 뿐)",
          rc == 0 and p and 4 in mids and 99 in mids and part_secid(p, 4) == 4, (rc, sorted(mids), out[-300:]))
    # N-2 op — 그 처리가 쓰지 않는 칸은 사전 검사 거절(#2)
    sqd = {"name": "s", "param": "op", "op": {"type": "squeeze", "target_pid": 1, "eps_x": 0.0, "eps_y": 0.001, "eps_z": 0.0},
           "field": "depth", "material": {"E": 210000.0, "nu": 0.3}, "bounds": [0.001, 0.01]}
    d, nodes, rc, out, rep = gap_case(binary, tmp, "n2", [(1, 0, 1, 0, 1, 0, 1, 2)], sqd, [0.002])
    refused_pre("N-2 op 칸이 그 처리가 쓰지 않는 칸(squeeze 의 depth) → op_field_unused", rc, out, rep, d, "op_field_unused")
    # N-3 같은 지문의 덱이 비었으면 existing 이 아니라 다시 짓는다(#3)
    d = stage(tmp, "n3")
    write_json(d, "candidates.json", [{"values": {"rib_t": 1.2, "can_t": 0.5}}])
    write_cfg(d)
    run(binary, d)
    p = decks(d)[0]
    good = open(p, "rb").read()
    open(p, "wb").close()
    rc, out, rep = run(binary, d)
    check("N-3 같은 지문의 0 바이트 덱 → 다시 짓는다(built · existing_rebuilt 경고 · 바이트가 처음과 같다)",
          rc == 0 and rep["candidates"][0]["state"] == "built" and "existing_rebuilt" in [w["kind"] for w in rep["warnings"]] and open(p, "rb").read() == good,
          (rc, rep and rep["candidates"][0]["state"], out[-300:]))
    # N-4 op 칸이 가리키는 바깥 파일(dat_file)이 바뀌면 일괄 열쇠가 바뀐다(#3)
    wv = {"name": "mf", "param": "op", "op": {"type": "warpage", "target_pid": 1, "dat_file": "w.dat", "plane": "xy", "unit": "mm", "mode": "deform"},
          "field": "morph_factor", "material": {"E": 210000.0, "nu": 0.3}, "bounds": [0.5, 2.0]}
    keys = []
    for k, amp in enumerate(("1.0", "5.0")):
        d = os.path.join(tmp, "n4_%d" % k)
        os.makedirs(d)
        box_deck(os.path.join(d, "deck.k"), [(1, 0, 10, 0, 10, 0, 2, 2)])
        with open(os.path.join(d, "w.dat"), "w") as f:
            f.write(open(os.path.join(REPO, "examples", "bend", "small", "warpage_3x3.dat")).read().replace("1.0", amp))
        write_json(d, "variables.json", [wv])
        write_json(d, "candidates.json", [{"values": {"mf": 1.0}}])
        write_cfg(d, bases=())
        rc, out, rep = run(binary, d)
        keys.append((rc, rep and rep["batch_key"], rep and rep["candidates"][0]["sha256"]))
    check("N-4 op 의 dat_file 내용이 다르면 일괄 열쇠 · 덱이 다르다", keys[0][0] == 0 and keys[1][0] == 0 and keys[0][1] != keys[1][1] and keys[0][2] != keys[1][2], keys)
    # N-5 *PART_INERTIA 파트를 옮기는 변수는 거절(#5)
    d = stage(tmp, "n5")
    s5 = open(os.path.join(d, "deck.k"), encoding="utf-8").read().replace("*PART\n$# BATTERY#6\nBATTERY#6\n$#     pid     secid       mid     eosid      hgid      grav    adpopt      tmid\n         6         6         6\n",
                                                                       "*PART_INERTIA\nBATTERY#6\n         6         6         6\n       0.0       0.0       0.0\n"
                                                                       "       1.0       0.0       0.0       1.0       0.0       1.0\n       0.0       0.0       0.0\n")
    open(os.path.join(d, "deck.k"), "w", encoding="utf-8", newline="\n").write(s5)
    write_json(d, "variables.json", [{"name": "mv", "param": "move", "target": "pid:6", "direction": [0, 0, 1], "bounds": [-1, 1]}])
    write_json(d, "candidates.json", [{"values": {"mv": 0.5}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("N-5 *PART_INERTIA 파트 옮김 → follow_refused(무게중심 · 관성이 따라가지 않는다)", rc, out, rep, d, "follow_refused")
    # N-6 상대 솔리드 안에 통째로 든 파트 — 간격 거절(#6)
    d, nodes, rc, out, rep = gap_case(binary, tmp, "n6", [(1, 4, 5, 4, 5, 4, 5, 1), (2, 0, 10, 0, 10, 0, 10, 2)], gv, [0.5])
    refused_pre("N-6 상대 솔리드 안에 통째로 들어 있다 → 사전 검사 gap_pierced(D14)", rc, out, rep, d, "gap_pierced")
    # N-7 강체로 돌린 셸의 몫 1 은 법선이 같은 쪽일 때만(사용자 결정 12-19 Q-b) — 180° · 120° 는 법선이 반대라 거절 · 80° 는 몫 1 로 짓는다(정본 셈이면 cos 80° = 0.17)
    d = os.path.join(tmp, "n7")
    os.makedirs(d)
    shutil.copy(os.path.join(EX, "deck.k"), os.path.join(d, "deck.k"))
    write_json(d, "variables.json", [{"name": "r", "param": "rotate", "target": "pid:4", "axis": [1, 0, 0], "pivot": [0, 0, 0], "bounds": [-180, 180]}])
    write_json(d, "candidates.json", [{"values": {"r": 180}}, {"values": {"r": 120}}, {"values": {"r": 80}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    rows = (rep or {}).get("candidates", [])
    st = [r["state"] for r in rows]
    mr = rows[2]["quality"]["min_ratio"] if len(rows) > 2 and rows[2]["quality"] else None
    check("N-7 셸 파트(PID 4) x 축 180° · 120° → 거절(법선 반대 · Q-b) · 80° → 짓는다(강체 · 같은 쪽 → min_ratio 1)",
          rc == 1 and st == ["refused", "refused", "built"] and mr == 1.0 and all("법선" in (r["why"] or "") for r in rows[:2]), (st, mr, out[-300:]))
    # N-8 T2 ~ T4 의 0.0 은 Default(T1) — 고르지 않음이 아니다(#8)
    d = stage(tmp, "n8")
    s8 = open(os.path.join(d, "deck.k"), encoding="utf-8").read().replace("       0.4       0.4       0.4       0.4", "       0.4       0.0       0.0       0.0")
    open(os.path.join(d, "deck.k"), "w", encoding="utf-8", newline="\n").write(s8)
    write_json(d, "variables.json", [vars0[1]])
    write_json(d, "candidates.json", [{"values": {"can_t": 0.55}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    p = decks(d)[0] if decks(d) else None
    check("N-8 T1 0.4 · T2 ~ T4 0.0 → 짓는다 · T1 = 0.55 · T2 ~ T4 의 0.0 은 그대로(Default T1)", rc == 0 and p and section_t(p, 4) == ["0.55", "0.0", "0.0", "0.0"],
          (rc, p and section_t(p, 4), out[-300:]))
    # N-9 질량 값 그대로(10 칸 — 반올림하지 않는다 · #9)
    d = stage(tmp, "n9")
    write_json(d, "variables.json", [{"name": "m6", "param": "add_mass", "target": "pid:6", "bounds": [0.0, 1e-3]}])
    write_json(d, "candidates.json", [{"values": {"m6": 0.000123456}}, {"values": {"m6": 0.000123457}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    vals = []
    for row in (rep or {}).get("candidates", []):
        f = os.path.join(d, "variants", rep["batch_key"], row["file"] or "")
        b = blocks(f, "*ELEMENT_MASS_PART") if row["state"] == "built" and os.path.isfile(f) else []
        vals.append(fnum(b[0][0][8:24]) if b else row["state"])
    check("N-9 ADDMASS 0.000123456 · 0.000123457 → 값 그대로 두 덱(F16 칸 · 두 지문이 한 덱이 되지 않는다)", rc == 0 and vals == [0.000123456, 0.000123457], (vals, out[-300:]))
    # N-10 LONG=Y 덱의 질량 카드는 20 칸(#4)
    d = stage(tmp, "n10")
    open(os.path.join(d, "deck.k"), "w", encoding="utf-8", newline="\n").write(TL.to_long(raw.decode("utf-8")))
    write_json(d, "variables.json", [{"name": "m6", "param": "add_mass", "target": "pid:6", "bounds": [0.0, 1.0]}])
    write_json(d, "candidates.json", [{"values": {"m6": 0.25}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    p = decks(d)[0] if decks(d) else None
    card = blocks(p, "*ELEMENT_MASS_PART")[0][0] if p and blocks(p, "*ELEMENT_MASS_PART") else ""
    check("N-10 LONG=Y 덱 → *ELEMENT_MASS_PART 카드가 20 칸(ID 칸 1 · ADDMASS 칸 0.25)", rc == 0 and card[:20].strip() == "6" and card[20:40].strip() == "0.25", (rc, repr(card)))
    # N-10b I10=Y 덱의 질량 카드는 I10 · F16(D1 — 실수 칸은 i10 에서도 16)
    d = os.path.join(tmp, "n10b")
    os.makedirs(d)
    with open(os.path.join(d, "deck.k"), "w", encoding="utf-8", newline="\n") as f:
        f.write("*KEYWORD I10=Y\n*NODE\n")
        k = 0
        for z in (0.0, 1.0):
            for y in (0.0, 1.0):
                for x in (0.0, 1.0):
                    k += 1
                    f.write("%10d%16.9e%16.9e%16.9e\n" % (k, x, y, z))
        f.write("*ELEMENT_SOLID\n%10d%10d" % (1, 1) + "".join("%10d" % n for n in (1, 2, 4, 3, 5, 6, 8, 7)) + "\n")
        f.write("*PART\nBOX\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n*MAT_ELASTIC\n%10d%10.3e%10.3e%10.3f\n*END\n" % (1, 1, 1, 1, 1, 1, 7.85e-9, 2.1e5, 0.3))
    write_json(d, "variables.json", [{"name": "m1", "param": "add_mass", "target": "pid:1", "bounds": [0.0, 1.0]}])
    write_json(d, "candidates.json", [{"values": {"m1": 0.25}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    p = decks(d)[0] if decks(d) else None
    card = blocks(p, "*ELEMENT_MASS_PART")[0][0] if p and blocks(p, "*ELEMENT_MASS_PART") else ""
    check("N-10b I10=Y 덱 → *ELEMENT_MASS_PART 카드가 I10 · F16(ID 칸 1 · ADDMASS 칸 0.25)", rc == 0 and card[:10].strip() == "1" and card[10:26] == "%16s" % "0.25", (rc, repr(card), out[-300:]))

    print("R 적대 검토 둘째(12-19 · 결정 「VA 검토 결정」) — 결함마다 하나")
    # R-1 일괄 열쇠에 정의 차례(D2) — 옮김은 정의 차례로 겹쳐 걸어 [mv, rt] 와 [rt, mv] 는 다른 덱이다 · 같은 output 에서 existing 으로 섞이지 않는다
    mv = {"name": "mv", "param": "move", "target": "pid:1", "direction": [1, 0, 0], "bounds": [0.0, 5.0]}
    rt = {"name": "rt", "param": "rotate", "target": "pid:1", "axis": [0, 0, 1], "pivot": [0, 0, 0], "bounds": [0.0, 180.0]}
    d = os.path.join(tmp, "r1")
    os.makedirs(d)
    box_deck(os.path.join(d, "deck.k"), [(1, 0, 1, 0, 1, 0, 1, 1)])
    res = []
    for order in ((mv, rt), (rt, mv)):
        write_json(d, "variables.json", list(order))
        write_json(d, "candidates.json", [{"values": {"mv": 2.0, "rt": 90.0}}])
        write_cfg(d, bases=())
        rc, out, rep = run(binary, d)
        row = ((rep or {}).get("candidates") or [{}])[0]
        res.append((rc, (rep or {}).get("batch_key"), row.get("state"), row.get("fingerprint"), row.get("sha256")))
    check("R-1 정의 차례만 바꾼 [rt, mv] → 다른 일괄 열쇠 · built(existing 아님) · 값 지문은 같고 덱은 다르다",
          res[0][0] == 0 and res[1][0] == 0 and res[0][1] != res[1][1] and res[1][2] == "built" and res[0][3] == res[1][3] and res[0][4] != res[1][4], res)
    # R-2 수 글자 정규화(D13) — bounds [0, 5] 와 [0.0, 5.0] · direction [1, 0, 0] 과 [1.0, 0, 0] 은 같은 열쇠
    keys = []
    for b, dr in (([0, 5], [1, 0, 0]), ([0.0, 5.0], [1.0, 0, 0.0])):
        write_json(d, "variables.json", [dict(mv, bounds=b, direction=dr)])
        write_json(d, "candidates.json", [{"values": {"mv": 2.0}}])
        rc, out, rep = run(binary, d)
        keys.append((rc, (rep or {}).get("batch_key")))
    check("R-2 수 글자만 다른 정의(2 · 2.0) → 같은 일괄 열쇠", keys[0][0] == 0 and keys[0] == keys[1], keys)
    # R-3 모르는 칸은 지나보내고 열쇠에 든다 · unit null 을 받는다(D7 — PY variant_candidates 줄 꼴)
    keys = []
    for extra in ({"title": "뚜껑 옮김", "unit": None, "label": "a"}, {"title": "뚜껑 옮김", "unit": None, "label": "b"}):
        write_json(d, "variables.json", [dict(mv, **extra)])
        write_json(d, "candidates.json", [{"values": {"mv": 2.0}}])
        rc, out, rep = run(binary, d)
        keys.append((rc, (rep or {}).get("batch_key"), kinds(rep)))
    check("R-3 title · label · unit null 을 받는다(rc 0) · 모르는 칸이 다르면 열쇠가 다르다", keys[0][0] == 0 and keys[1][0] == 0 and keys[0][1] != keys[1][1], keys)
    # R-4 맞닿음은 닿음(D3) — 발자국이 다른 두 상자가 같은 평면에 맞닿아 놓였다(절점 나눔 없음) · 맞대기 0 · 0.5 를 둘 다 짓는다(좁은 위 · 넓은 위)
    gd = {"name": "g", "param": "gap", "target": "pid:1", "other": "pid:2", "direction": [0, 0, -1], "bounds": [0, 3]}
    Bw = (2, 0, 4, 0, 4, 0, 2, 2)
    res = []
    for tag, A in (("r4n", (1, 1, 2, 1, 2, 2, 3, 1)), ("r4w", (1, -1, 5, -1, 5, 2, 3, 2))):
        d, nodes, rc, out, rep = gap_case(binary, tmp, tag, [A, Bw], gd, [0.0, 0.5])
        st = [r["state"] for r in (rep or {}).get("candidates", [])]
        zs = []
        for row in (rep or {}).get("candidates", []):
            if row["state"] == "built":
                got = read_deck(os.path.join(d, "variants", rep["batch_key"], row["file"]))[0]
                zs.append(round(min(got[n][2] for n in pid_nodes(os.path.join(d, "deck.k"), {1})), 9))
        res.append((tag, rc, st, zs, kinds(rep)))
    check("R-4 맞닿은 상자(좁은 위 · 넓은 위) → 맞대기 0 · 0.5 를 짓는다(위 상자 바닥 z 2.0 · 2.5)",
          all(r[1] == 0 and r[2] == ["built", "built"] and r[3] == [2.0, 2.5] for r in res), res)
    # R-4b 같은 격자 두 상자를 절점을 겹쳐(나누지 않고) 쌓아 비스듬히 돌렸다 — 맞닿은 모서리 가운데가 상대 모서리 위라 반올림이 반직선 수를 바꾸던 것(말뭉치
    #      Impact 덱 27) · 겉면 위(공차 안)는 안이 아니다
    d = os.path.join(tmp, "r4b")
    os.makedirs(d)
    box_deck(os.path.join(d, "deck.k"), [(1, 0, 1, 0, 1, 1, 2, 3), (2, 0, 1, 0, 1, 0, 1, 3)])
    ang = (0.17, 0.71, 0.33)

    def rot3(v):
        x, y, z = v
        y, z = math.cos(ang[0]) * y - math.sin(ang[0]) * z, math.sin(ang[0]) * y + math.cos(ang[0]) * z
        x, z = math.cos(ang[1]) * x + math.sin(ang[1]) * z, -math.sin(ang[1]) * x + math.cos(ang[1]) * z
        x, y = math.cos(ang[2]) * x - math.sin(ang[2]) * y, math.sin(ang[2]) * x + math.cos(ang[2]) * y
        return x, y, z
    lines, kw = [], None
    for l in open(os.path.join(d, "deck.k"), encoding="utf-8").read().splitlines():
        if l.startswith("*"):
            kw = l
        elif kw == "*NODE" and l.strip():
            l = "%8d%16.9e%16.9e%16.9e" % ((int(l[:8]),) + rot3((float(l[8:24]), float(l[24:40]), float(l[40:56]))))
        lines.append(l)
    write_lines(os.path.join(d, "deck.k"), lines)
    write_json(d, "variables.json", [{"name": "g", "param": "gap", "target": "pid:1", "other": "pid:2", "direction": list(rot3((0, 0, -1))), "bounds": [0, 3]}])
    write_json(d, "candidates.json", [{"values": {"g": 0.0}}, {"values": {"g": 0.5}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    check("R-4b 절점이 겹친 같은 격자 두 상자를 비스듬히 쌓음 → 맞대기 0 · 0.5 를 짓는다(겉면 위는 안이 아니다)",
          rc == 0 and [r["state"] for r in rep["candidates"]] == ["built", "built"], (rc, kinds(rep), out[-300:]))
    # R-5 예제 덱(하우징 위에 부품이 맞닿아 놓임)의 배터리 ↔ 하우징 · PCB ↔ 하우징 gap 0 · 0.5
    res = []
    for tag, tgt in (("r5b", 6), ("r5p", 5)):
        d = stage(tmp, tag)
        write_json(d, "variables.json", [{"name": "g", "param": "gap", "target": "pid:%d" % tgt, "other": "pid:1", "direction": [0, 0, -1], "bounds": [0, 3]}])
        write_json(d, "candidates.json", [{"values": {"g": 0.0}}, {"values": {"g": 0.5}}])
        write_cfg(d, bases=())
        rc, out, rep = run(binary, d)
        res.append((tag, rc, [r["state"] for r in (rep or {}).get("candidates", [])], kinds(rep)))
    check("R-5 예제 덱 배터리 ↔ 하우징 · PCB ↔ 하우징 맞대기 0 · 0.5 → 짓는다", all(r[1] == 0 and r[2] == ["built", "built"] for r in res), res)
    # R-6 뒤 단계가 맞춘 간격을 바꾸면 거절(D4) — gap 뒤 op squeeze(옮길 쪽을 누른다) · gap 뒤 move(상대를 옮긴다)
    sqv = {"name": "ez", "param": "op", "op": {"type": "squeeze", "target_pid": 1, "eps_x": 0.0, "eps_y": 0.0, "eps_z": 0.0},
           "field": "eps_z", "material": {"E": 210000.0, "nu": 0.3}, "bounds": [-0.2, 0.0]}
    res = []
    for tag, second, vals in (("r6a", sqv, {"g": 0.5, "ez": -0.08}), ("r6b", {"name": "mb", "param": "move", "target": "pid:2", "direction": [0, 0, 1], "bounds": [0, 2]},
                                                                      {"g": 0.5, "mb": 1.0})):
        d = os.path.join(tmp, tag)
        os.makedirs(d)
        box_deck(os.path.join(d, "deck.k"), [A, B])
        write_json(d, "variables.json", [gv, second])
        write_json(d, "candidates.json", [{"values": vals}])
        write_cfg(d, bases=())
        rc, out, rep = run(binary, d)
        row = ((rep or {}).get("candidates") or [{}])[0]
        res.append((tag, rc, row.get("state"), (row.get("why") or "")[:120]))
    check("R-6 gap 뒤 op · move 가 간격을 바꾸면 끝 자리에서 다시 재어 거절(D4)", all(r[1] == 1 and r[2] == "refused" and "다시 재" in r[3] for r in res), res)
    # R-6c 다시 재기의 공차는 자리 크기의 1e-9 — 뒤 옮김이 간격을 1e-4 만 바꿔도 거절(검토 12-20 시험 구멍 V5 — 공차를 1e-3 로 넓히면 짓던 것)
    d = os.path.join(tmp, "r6c")
    os.makedirs(d)
    box_deck(os.path.join(d, "deck.k"), [A, B])
    write_json(d, "variables.json", [gv, {"name": "mb", "param": "move", "target": "pid:2", "direction": [0, 0, 1], "bounds": [0, 2]}])
    write_json(d, "candidates.json", [{"values": {"g": 0.5, "mb": 1e-4}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    row = ((rep or {}).get("candidates") or [{}])[0]
    check("R-6c gap 0.5 뒤 move 1e-4 — 끝 자리 간격 0.5001 ≠ 0.5 → 다시 재어 거절(D4 공차는 1e-9 × 크기)",
          rc == 1 and row.get("state") == "refused" and "다시 재" in (row.get("why") or ""), (rc, row.get("state"), (row.get("why") or "")[:160]))
    # R-7 지목 꼴이 달라도 같은 대상이면 정의째 거절(D5) — section:id:4(PID 4 · 9)와 pid:4 · contact:id:7 과 contact:title:BAT_TO_HOUSING(같은 접촉)
    d = stage(tmp, "r7a")
    write_json(d, "variables.json", [{"name": "ta", "param": "shell_t", "target": "section:id:4", "bounds": [0.5, 1.0]},
                                     {"name": "tb", "param": "shell_t", "target": "pid:4", "bounds": [0.5, 1.0]}])
    write_json(d, "candidates.json", [{"values": {"ta": 0.6, "tb": 0.9}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("R-7a section:id:4 와 pid:4(같은 섹션) → target_clash", rc, out, rep, d, "target_clash")
    d = stage(tmp, "r7b")
    append_before_end(os.path.join(d, "deck.k"), contact % "       0.1       0.0")
    write_json(d, "variables.json", [{"name": "fa", "param": "friction", "target": "contact:id:7", "bounds": [0.0, 1.0]},
                                     {"name": "fb", "param": "friction", "target": "contact:title:BAT_TO_HOUSING", "bounds": [0.0, 1.0]}])
    write_json(d, "candidates.json", [{"values": {"fa": 0.3, "fb": 0.4}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("R-7b contact:id:7 과 contact:title:BAT_TO_HOUSING(같은 접촉) → target_clash", rc, out, rep, d, "target_clash")
    # R-8 셸도 「통째로 듦」(D6) — 솔리드 상자 안에 셸 판이 통째로 있다(옮길 쪽 셸 · 솔리드 둘 다)
    res = []
    for tag, tgt, oth in (("r8s", 1, 2), ("r8b", 2, 1)):
        d = os.path.join(tmp, tag)
        os.makedirs(d)
        mixed_deck(os.path.join(d, "deck.k"), [(2, 0, 10, 0, 10, 0, 10, 2)], [(1, 3, 6, 3, 6, 5.0, 2)])
        write_json(d, "variables.json", [{"name": "g", "param": "gap", "target": "pid:%d" % tgt, "other": "pid:%d" % oth, "direction": [0, 0, 1], "bounds": [0, 3]}])
        write_json(d, "candidates.json", [{"values": {"g": 0.2}}])
        write_cfg(d, bases=())
        rc, out, rep = run(binary, d)
        res.append((tag, rc, kinds(rep), bool(decks(d))))
    check("R-8 솔리드 안에 통째로 든 셸 판 → 사전 검사 gap_pierced(옮길 쪽이 셸이든 솔리드든)", all(r[1] == 1 and "gap_pierced" in r[2] and not r[3] for r in res), res)
    # R-8b 셸 판이 솔리드 아래 면에 맞닿았다(겉면 위 — 안이 아니다) → 짓는다
    d = os.path.join(tmp, "r8c")
    os.makedirs(d)
    mixed_deck(os.path.join(d, "deck.k"), [(2, 0, 4, 0, 4, 1, 3, 2)], [(1, 1, 3, 1, 3, 1.0, 2)])
    write_json(d, "variables.json", [{"name": "g", "param": "gap", "target": "pid:1", "other": "pid:2", "direction": [0, 0, 1], "bounds": [0, 3]}])
    write_json(d, "candidates.json", [{"values": {"g": 0.0}}, {"values": {"g": 0.5}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    check("R-8b 솔리드 아래 면에 맞닿은 셸 판 → 맞대기 0 · 0.5 를 짓는다", rc == 0 and [r["state"] for r in rep["candidates"]] == ["built", "built"], (rc, kinds(rep), out[-300:]))
    # R-9 묶는 접촉 SPOTWELD(D9) → friction_tied
    for tag, kw in (("r9a", "SPOTWELD_ID"), ("r9b", "SPOTWELD_WITH_TORSION_ID")):
        d = stage(tmp, tag)
        append_before_end(os.path.join(d, "deck.k"), (contact % "       0.1       0.0").replace("AUTOMATIC_SURFACE_TO_SURFACE_ID", kw))
        write_json(d, "variables.json", [{"name": "fs", "param": "friction", "target": "contact:id:7", "bounds": [0.0, 1.0]}])
        write_json(d, "candidates.json", [{"values": {"fs": 0.3}}])
        write_cfg(d, bases=())
        rc, out, rep = run(binary, d)
        refused_pre("R-9 *CONTACT_%s → friction_tied(묶는 접촉)" % kw, rc, out, rep, d, "friction_tied")
    # R-10 고운 상자 대 큰 판 한 장의 간격 — 칸 크기는 쪽마다(D11) · 1.5 GB 안에서 짓는다
    d = os.path.join(tmp, "r10")
    os.makedirs(d)
    mixed_deck(os.path.join(d, "deck.k"), [(1, 0, 1, 0, 1, 1, 2, 30)], [(2, -500, 500, -500, 500, 0.0, 1)])
    write_json(d, "variables.json", [{"name": "g", "param": "gap", "target": "pid:1", "other": "pid:2", "direction": [0, 0, -1], "bounds": [0, 3]}])
    write_json(d, "candidates.json", [{"values": {"g": 0.5}}])
    write_cfg(d, bases=())
    import resource
    p = subprocess.run([binary, "deck_variants", "cfg.yaml"], capture_output=True, text=True, timeout=600, cwd=d,
                       preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (1536 << 20, 1536 << 20)))
    rep = json.load(open(os.path.join(d, "report.json"), encoding="utf-8")) if os.path.isfile(os.path.join(d, "report.json")) else None
    check("R-10 상자 30³ 대 1000 판 한 장 gap → 1.5 GB 안에서 짓는다(예전 3.7 GB)", p.returncode == 0 and rep and rep["counts"]["built"] == 1, (p.returncode, (p.stdout + p.stderr)[-300:]))
    # R-10b 한 쪽에 고운 상자와 큰 판이 섞였다 — 그 쪽 평균 칸에 큰 판 삼각형이 칸 수백만을 덮지 않게 상한(D11 — 큰 삼각형은 따로)
    d = os.path.join(tmp, "r10b")
    os.makedirs(d)
    mixed_deck(os.path.join(d, "deck.k"), [(1, 0, 1, 0, 1, 1, 2, 4), (3, 600, 601, 600, 601, -3, -2, 30)], [(2, -500, 500, -500, 500, 0.0, 1)])
    write_json(d, "variables.json", [{"name": "g", "param": "gap", "target": "pid:1", "other": "pids:2,3", "direction": [0, 0, -1], "bounds": [0, 3]}])
    write_json(d, "candidates.json", [{"values": {"g": 0.5}}])
    write_cfg(d, bases=())
    p = subprocess.run([binary, "deck_variants", "cfg.yaml"], capture_output=True, text=True, timeout=600, cwd=d,
                       preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (1536 << 20, 1536 << 20)))
    rep = json.load(open(os.path.join(d, "report.json"), encoding="utf-8")) if os.path.isfile(os.path.join(d, "report.json")) else None
    check("R-10b 상대 쪽에 고운 상자 30³ 과 1000 판이 섞였다 → 1.5 GB 안에서 짓는다", p.returncode == 0 and rep and rep["counts"]["built"] == 1, (p.returncode, (p.stdout + p.stderr)[-300:]))
    # R-11 나눠 쓰는 섹션의 shell_t — 쉼표 꼴은 사본을 지어 그 두께만 바꾼다(2026-12-26). 사본을 지을 수 없는 섹션(ELFORM 101 — 덧카드 수를 모른다)은 후보와 무관하므로 사전 검사가 거절한다(D14)
    for tag, sec in (("r11", "1,2\n1.0,1.0,1.0,1.0\n"), ("r11u", "%10d%10d\n%10.3f%10.3f%10.3f%10.3f\n" % (1, 101, 1, 1, 1, 1))):
        d = os.path.join(tmp, tag)
        os.makedirs(d)
        mixed_deck(os.path.join(d, "deck.k"), [], [(1, 0, 1, 0, 1, 0.0, 2), (2, 0, 1, 0, 1, 2.0, 2)])
        s11 = open(os.path.join(d, "deck.k"), encoding="utf-8").read()
        s11 = s11.replace("*SECTION_SHELL\n%10d%10d\n%10.3f%10.3f%10.3f%10.3f\n" % (2, 2, 1, 1, 1, 1), "")
        s11 = s11.replace("*SECTION_SHELL\n%10d%10d\n%10.3f%10.3f%10.3f%10.3f\n" % (1, 2, 1, 1, 1, 1), "*SECTION_SHELL\n" + sec)
        s11 = s11.replace("PLATE2\n%10d%10d%10d\n" % (2, 2, 2), "PLATE2\n%10d%10d%10d\n" % (2, 1, 2))
        open(os.path.join(d, "deck.k"), "w", encoding="utf-8", newline="\n").write(s11)
        write_json(d, "variables.json", [{"name": "t", "param": "shell_t", "target": "pid:1", "bounds": [0.5, 3]}])
        write_json(d, "candidates.json", [{"values": {"t": 2.5}}, {"values": {"t": 1.5}}])
        write_cfg(d, bases=())
        rc, out, rep = run(binary, d)
        if tag == "r11u":
            refused_pre("R-11 사본을 지을 수 없는 섹션(ELFORM 101)을 나눠 쓰는 shell_t → 사전 검사 shell_t_section(후보마다 같은 거절이 아니다)", rc, out, rep, d, "shell_t_section")
            continue
        two = [open(os.path.join(d, rep["output_dir"], c["file"]), encoding="utf-8").read() for c in rep["candidates"]] if rc == 0 and rep else []
        check("R-11 쉼표 꼴 섹션을 나눠 쓰는 shell_t → 둘 다 짓는다 · 원 섹션은 글자 그대로 · 대상만 새 두께의 사본으로",
              len(two) == 2 and all("*SECTION_SHELL\n" + sec in k and "PLATE1\n%10d%10d%10d" % (1, 2, 1) in k and "%10d%10d\n" % (2, 2) + ("%10s" % t) * 4 in k
                                      for k, t in zip(two, ("2.5", "1.5"))), (rc, rep and rep.get("problems"), out[-300:]))
    # R-12 모프가 삼각 셸을 제 평면에서 거울로 뒤집는다(코너 거리 그대로 · 법선 반대 — Q-b) → 거절
    d = os.path.join(tmp, "r12")
    os.makedirs(d)
    N = {1: (0, 0, 0), 2: (1, 0, 0), 3: (0, 1, 0)}
    write_lines(os.path.join(d, "deck.k"), ["*KEYWORD", "*NODE"] + ["%8d%16.9e%16.9e%16.9e" % (i, *N[i]) for i in sorted(N)] +
                ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 3), "*PART", "P1", "%10d%10d%10d" % (1, 1, 1),
                 "*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1),
                 "*MAT_ELASTIC", "%10d%10.3e%10.3e%10.3f" % (1, 7.85e-9, 2.1e5, 0.3), "*END"])
    make_basis(d, "w", [1], {2: (-1.0, 1.0, 0.0), 3: (1.0, -1.0, 0.0)}, baseline=1.0, delta=1.0, valid=(0.0, 2.0))
    write_json(d, "variables.json", [{"name": "w", "kind": "morph_basis", "target": "x", "unit": "mm", "bounds": [0.0, 2.0], "baseline": 1.0}])
    write_json(d, "candidates.json", [{"values": {"w": 2.0}}])
    write_cfg(d, bases=("basis.json",))
    rc, out, rep = run(binary, d)
    row = ((rep or {}).get("candidates") or [{}])[0]
    check("R-12 제 평면에서 거울로 뒤집힌 삼각 셸(코너 거리 그대로) → 거절(법선 · min_ratio −1)", rc == 1 and row.get("state") == "refused" and "법선" in (row.get("why") or ""),
          (rc, row.get("why"), out[-300:]))
    # 강체(코너 거리 그대로)여도 넓이 법선이 반대쪽이면 몫 1 이 아니라 꼭짓점 셈(−1)을 싣는다(Q-b — 검토 12-20 시험 구멍 V7 「같은 쪽」 을 끄면 1 로 실렸다)
    q12 = row.get("quality") or {}
    check("R-12b 그 셸의 quality.min_ratio 는 −1(강체 갈래는 법선이 같은 쪽일 때만)", q12.get("min_ratio") is not None and abs(q12["min_ratio"] + 1.0) < 1e-9, q12)
    # R-13 셸 잡음(Q-c · Q2) — 앞 셋이 한 줄인 사각 셸(follow 이웃)을 조금 늘여도 거절하지 않는다(예전엔 몫 0 으로 거절 · 앞 법선은 대각선 외적이라 선다)
    d = os.path.join(tmp, "r13")
    os.makedirs(d)
    N = {1: (0, 0, 0), 2: (0.5, 0, 0), 3: (1, 0, 0), 4: (0.5, 1, 0), 5: (1.5, 1, 0), 6: (1.5, 2, 0), 7: (0.5, 2, 0)}
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.9e%16.9e%16.9e" % (i, *N[i]) for i in sorted(N)]
    L += ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4), "%8d%8d%8d%8d%8d%8d" % (2, 2, 4, 5, 6, 7)]
    for q in (1, 2):
        L += ["*PART", "P%d" % q, "%10d%10d%10d" % (q, q, 1), "*SECTION_SHELL", "%10d%10d" % (q, 2), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1)]
    write_lines(os.path.join(d, "deck.k"), L + ["*MAT_ELASTIC", "%10d%10.3e%10.3e%10.3f" % (1, 7.85e-9, 2.1e5, 0.3), "*END"])
    write_json(d, "variables.json", [{"name": "mv", "param": "move", "target": "pid:2", "direction": [1, 0, 0], "bounds": [-1, 1]}])
    write_json(d, "candidates.json", [{"values": {"mv": 0.01}}, {"values": {"mv": -0.01}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    check("R-13 앞 셋이 한 줄인 사각 셸을 ±0.01 늘임 → 둘 다 짓는다(대각선 법선으로 재고 한 줄인 꼭짓점은 건넌다)", rc == 0 and [r["state"] for r in rep["candidates"]] == ["built", "built"], (rc, out[-300:]))
    # R-13b 한 줄인 꼭짓점의 이웃이 움직여도(꼭짓점 2 의 이웃 3 을 나눈 셸을 ±0.01 y) 그 꼭짓점은 잡음으로 건넌다(앞 외적 0 — 몫이 무한이 되지 않게)
    d = os.path.join(tmp, "r13b")
    os.makedirs(d)
    N = {1: (0, 0, 0), 2: (0.5, 0, 0), 3: (1, 0, 0), 4: (0.5, 1, 0), 5: (2, 0, 0), 6: (2, 1, 0), 7: (1, 1, 0)}
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.9e%16.9e%16.9e" % (i, *N[i]) for i in sorted(N)]
    L += ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4), "%8d%8d%8d%8d%8d%8d" % (2, 2, 3, 5, 6, 7)]
    for q in (1, 2):
        L += ["*PART", "P%d" % q, "%10d%10d%10d" % (q, q, 1), "*SECTION_SHELL", "%10d%10d" % (q, 2), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1)]
    write_lines(os.path.join(d, "deck.k"), L + ["*MAT_ELASTIC", "%10d%10.3e%10.3e%10.3f" % (1, 7.85e-9, 2.1e5, 0.3), "*END"])
    write_json(d, "variables.json", [{"name": "mv", "param": "move", "target": "pid:2", "direction": [0, 1, 0], "bounds": [-1, 1]}])
    write_json(d, "candidates.json", [{"values": {"mv": 0.01}}, {"values": {"mv": -0.01}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    check("R-13b 한 줄인 꼭짓점의 이웃을 ±0.01 옮김 → 둘 다 짓는다(그 꼭짓점은 건넘)", rc == 0 and [r["state"] for r in rep["candidates"]] == ["built", "built"], (rc, out[-300:]))
    # R-14 2차 사면체의 코너만 옮기고 중간절점은 그대로(D10) — 코너 4 를 +2 → 중간절점 9 가 모서리 1-4 의 0.17 자리 → 거절 · +0.2 → 0.37 자리 → 짓는다
    d = os.path.join(tmp, "r14")
    os.makedirs(d)
    shutil.copyfile(os.path.join(REPO, "examples", "tet10", "tet10_result.k"), os.path.join(d, "deck.k"))
    make_basis(d, "w", [1], {4: (0.0, 0.0, 1.0)}, baseline=0.0, delta=1.0, valid=(0.0, 3.0))
    write_json(d, "variables.json", [{"name": "w", "kind": "morph_basis", "target": "x", "unit": "mm", "bounds": [0.0, 3.0], "baseline": 0.0}])
    write_json(d, "candidates.json", [{"values": {"w": 2.0}}, {"values": {"w": 0.2}}])
    write_cfg(d, bases=("basis.json",))
    rc, out, rep = run(binary, d)
    rows = (rep or {}).get("candidates", [])
    check("R-14 코너만 옮긴 2차 사면체 — +2 는 중간절점이 1/4 ~ 3/4 밖이라 거절 · +0.2 는 짓는다",
          rc == 1 and [r["state"] for r in rows] == ["refused", "built"] and "1/4 ~ 3/4" in (rows[0]["why"] or ""), ([(r["state"], r["why"]) for r in rows], out[-300:]))
    # R-15 매뉴얼 꼴 쐐기(N1 N2 N3 N4 N5 N5 N6 N6 — 리더가 차례를 바꾸지 않는 PENTA6)도 min_ratio 를 잰다 — 이웃 육면체를 내려 쐐기를 10 % 로 누르면 거절
    d = os.path.join(tmp, "r15")
    os.makedirs(d)
    N = {1: (0, 0, 0), 2: (1, 0, 0), 3: (1, 1, 0), 4: (0, 1, 0), 5: (0.5, 0, 1), 6: (0.5, 1, 1), 7: (1.5, 0, 1), 8: (1.5, 1, 1),
         9: (0.5, 0, 2), 10: (1.5, 0, 2), 11: (1.5, 1, 2), 12: (0.5, 1, 2)}
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.9e%16.9e%16.9e" % (i, *N[i]) for i in sorted(N)]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % x for x in (1, 2, 3, 4, 5, 5, 6, 6)),
          "%8d%8d" % (2, 2) + "".join("%8d" % x for x in (5, 7, 8, 6, 9, 10, 11, 12))]
    for q in (1, 2):
        L += ["*PART", "P%d" % q, "%10d%10d%10d" % (q, q, 1), "*SECTION_SOLID", "%10d%10d" % (q, 1)]
    write_lines(os.path.join(d, "deck.k"), L + ["*MAT_ELASTIC", "%10d%10.3e%10.3e%10.3f" % (1, 7.85e-9, 2.1e5, 0.3), "*END"])
    write_json(d, "variables.json", [{"name": "mv", "param": "move", "target": "pid:2", "direction": [0, 0, 1], "bounds": [-1, 1]}])
    write_json(d, "candidates.json", [{"values": {"mv": -0.9}}, {"values": {"mv": -0.5}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    rows = (rep or {}).get("candidates", [])
    mr = rows[1]["quality"]["min_ratio"] if len(rows) > 1 and rows[1]["quality"] else None
    check("R-15 매뉴얼 꼴 쐐기를 10 % 로 누름 → min_ratio 0.2 아래 거절 · 50 % → 짓는다(min_ratio 0.5)",
          rc == 1 and [r["state"] for r in rows] == ["refused", "built"] and "min_ratio" in (rows[0]["why"] or "") and mr is not None and abs(mr - 0.5) < 1e-9,
          ([(r["state"], r["why"], r["quality"]) for r in rows], out[-300:]))
    # R-16 원점에서 먼 덱(좌표 2e5)의 되읽기 공차(D12) — 쓰는 글의 유효숫자 10 이 대각 공차를 넘던 것
    d, nodes, rc, out, rep = gap_case(binary, tmp, "r16", [(1, 200000, 200010, 200000, 200010, 200000, 200010, 2)],
                                      {"name": "mv", "param": "move", "target": "pid:1", "direction": [1, 1, 1], "bounds": [-5, 5]}, [0.123457])
    check("R-16 좌표 2e5 · 크기 10 상자의 move 0.123457(대각) → 짓는다(되읽기 공차는 자리 크기의 1e-8 까지)", rc == 0 and rep and rep["counts"]["built"] == 1, (rc, out[-300:]))
    # R-17 셈 밖 이웃이 있으면 거절(사용자 결정 12-19 RB 검토 Q1) — 꼴을 모르는 축퇴 꼴(n1 n2 n3 n3 n4 n4 n4 n4 — 리더는 육면체로 둔다)이 옮긴 절점에 닿는다
    d = os.path.join(tmp, "r17")
    os.makedirs(d)
    N = {1: (0, 0, 0), 2: (1, 0, 0), 3: (0, 1, 0), 4: (0, 0, 1), 5: (1, 0, 1), 6: (0, 1, 1), 7: (1, 1, 1), 8: (1, 0, 2), 9: (0, 0, 2), 10: (0, 1, 2), 11: (1, 1, 2)}
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.9e%16.9e%16.9e" % (i, *N[i]) for i in sorted(N)]
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % x for x in (1, 2, 3, 3, 4, 4, 4, 4)),
          "%8d%8d" % (2, 2) + "".join("%8d" % x for x in (4, 5, 7, 6, 9, 8, 11, 10))]
    for q in (1, 2):
        L += ["*PART", "P%d" % q, "%10d%10d%10d" % (q, q, 1), "*SECTION_SOLID", "%10d%10d" % (q, 1)]
    write_lines(os.path.join(d, "deck.k"), L + ["*MAT_ELASTIC", "%10d%10.3e%10.3e%10.3f" % (1, 7.85e-9, 2.1e5, 0.3), "*END"])
    write_json(d, "variables.json", [{"name": "mv", "param": "move", "target": "pid:2", "direction": [0, 0, 1], "bounds": [-1, 1]}])
    write_json(d, "candidates.json", [{"values": {"mv": 0.1}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    why = ((rep or {}).get("candidates") or [{}])[0].get("why") or ""
    check("R-17 꼴을 모르는 축퇴 꼴 이웃(follow)이 옮긴 절점에 닿는다 → 그 후보 거절(셈 밖은 못 본 것)", rc == 1 and "셈 밖" in why, (rc, why[:300], out[-300:]))
    # R-19 ~ R-21 처음부터 납작한(부피 0) 이웃은 셈 밖에서 빼고 수만 싣는다(사용자 결정 12-19 물음 6 「처음부터 모서리가 다 잡음인(부피 0 — 납작한) 요소는 셈 밖에서
    #     빼고 보고에 그 수만 싣는다 — 꼴을 모르는 요소만 거절한다(RB follow · VA 후보 둘 다).」) — 두께 0 접착 요소 · offset 납작 층 · 비스듬히 돌린 납작 육면체
    def flat_case(tag, N, elems, moved_pid, direction, rot=None):
        d = os.path.join(tmp, tag)
        os.makedirs(d)
        P = {i: (rot3(v) if rot else v) for i, v in N.items()}
        L = ["*KEYWORD", "*NODE"] + ["%8d%16.9e%16.9e%16.9e" % (i, *P[i]) for i in sorted(P)]
        L += ["*ELEMENT_SOLID"] + ["%8d%8d" % (e, q) + "".join("%8d" % x for x in c) for e, q, c in elems]
        for q in sorted({q for _, q, _ in elems}):
            L += ["*PART", "P%d" % q, "%10d%10d%10d" % (q, q, 1), "*SECTION_SOLID", "%10d%10d" % (q, 1)]
        write_lines(os.path.join(d, "deck.k"), L + ["*MAT_ELASTIC", "%10d%10.3e%10.3e%10.3f" % (1, 7.85e-9, 2.1e5, 0.3), "*END"])
        dv = rot3(direction) if rot else direction
        write_json(d, "variables.json", [{"name": "mv", "param": "move", "target": "pid:%d" % moved_pid, "direction": list(dv), "bounds": [-1, 1]}])
        write_json(d, "candidates.json", [{"values": {"mv": 0.1}}])
        write_cfg(d, bases=())
        rc, out, rep = run(binary, d)
        row = ((rep or {}).get("candidates") or [{}])[0]
        return rc, row.get("state"), (row.get("quality") or {}).get("flat"), (row.get("why") or "")[:200]
    box = lambda base, z0: {base + k: (x, y, z0 + z) for k, (x, y, z) in enumerate([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)], 1)}
    N = dict(box(0, 0.0))
    N.update(box(8, 1.0))
    czm = [(1, 2, [1, 2, 3, 4, 5, 6, 7, 8]), (2, 1, [9, 10, 11, 12, 13, 14, 15, 16]), (3, 3, [5, 6, 7, 8, 9, 10, 11, 12])]
    res = flat_case("r19", N, czm, 1, (0, 0, 1))
    check("R-19 두께 0 접착 요소(CZM — 위 · 아래 절점이 겹침)의 이웃을 옮김 → 짓는다 · flat 1", res[0] == 0 and res[1] == "built" and res[2] == 1, res)
    # 처음부터 납작한 요소가 뒤에 크게 뒤집히면 거절(사용자 결정 12-20 RB-Q2) — 같은 CZM 을 위 상자가 −0.1 파고들게(뒤 모서리 부피 −0.1 · 납작 잣대 밖)
    res = flat_case("r19b", N, czm, 1, (0, 0, -1))
    check("R-19b 위 상자가 CZM 을 뚫고 −0.1 내려옴 → 새로 뒤집힌 솔리드로 거절(flat 0)", res[0] == 1 and res[1] == "refused" and "새로 뒤집힌 솔리드" in res[3], res)
    N = dict(box(0, 0.0))
    N.update({9: (0, 0, 0.2), 10: (1, 0, 0.2), 11: (1, 0, 1.2), 12: (0, 0, 1.2)})
    wall = [(1, 1, [1, 2, 3, 4, 5, 6, 7, 8]), (2, 2, [1, 2, 6, 5, 9, 10, 11, 12])]
    res = flat_case("r20", N, wall, 1, (1, 0, 0))
    check("R-20 offset 납작 층(여덟 절점이 한 평면)의 이웃을 옮김 → 짓는다 · flat 1", res[0] == 0 and res[1] == "built" and res[2] == 1, res)
    res = flat_case("r21", N, wall, 1, (1, 0, 0), rot=True)
    check("R-21 같은 납작 층을 비스듬히 돌린 덱 → 짓는다 · flat 1(납작 판정은 요소 크기의 세제곱 잣대 — 잡음 ÷ 잡음 몫이 되지 않게)", res[0] == 0 and res[1] == "built" and res[2] == 1, res)
    # R-18 셸 몫은 꼭짓점마다(사용자 결정 12-19 RB 검토 Q2) — 한 꼭짓점을 옮겨 두 꼭짓점이 뒤집힌 사각 셸(대각 법선 · 앞 셋 법선은 그대로)도 거절
    d = os.path.join(tmp, "r18")
    os.makedirs(d)
    N = {1: (0, 0, 0), 2: (1, 0, 0), 3: (1, 1, 0), 4: (0, 1, 0)}
    write_lines(os.path.join(d, "deck.k"), ["*KEYWORD", "*NODE"] + ["%8d%16.9e%16.9e%16.9e" % (i, *N[i]) for i in sorted(N)] +
                ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4), "*PART", "P1", "%10d%10d%10d" % (1, 1, 1),
                 "*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1),
                 "*MAT_ELASTIC", "%10d%10.3e%10.3e%10.3f" % (1, 7.85e-9, 2.1e5, 0.3), "*END"])
    make_basis(d, "w", [1], {4: (1.5, -0.2, 0.0)}, baseline=0.0, delta=1.0, valid=(0.0, 1.0))
    write_json(d, "variables.json", [{"name": "w", "kind": "morph_basis", "target": "x", "unit": "mm", "bounds": [0.0, 1.0], "baseline": 0.0}])
    write_json(d, "candidates.json", [{"values": {"w": 1.0}}, {"values": {"w": 0.1}}])
    write_cfg(d, bases=("basis.json",))
    rc, out, rep = run(binary, d)
    rows = (rep or {}).get("candidates", [])
    check("R-18 꼭짓점 둘이 뒤집힌 사각 셸 → min_ratio(꼭짓점마다) −0.7 로 거절 · 조금 옮긴 것은 짓는다",
          rc == 1 and [r["state"] for r in rows] == ["refused", "built"] and "min_ratio" in (rows[0]["why"] or ""), ([(r["state"], r["why"]) for r in rows], out[-300:]))

    print("S 시험 구멍(적대 검토 둘째 2 절 — 묶음 변이 열하나가 꺼도 초록이던 거절 · 경고 갈래)")
    # S-1 gap 두 쪽이 절점을 나눠 쓴다
    d, nodes, rc, out, rep = gap_case(binary, tmp, "s1", [(1, 0, 1, 0, 1, 0, 1, 1), (2, 0, 1, 0, 1, 1, 2, 1)], gv, [0.5], share=True)
    refused_pre("S-1 gap 의 두 쪽이 절점을 나눠 쓴다 → gap_shared_nodes", rc, out, rep, d, "gap_shared_nodes")
    # S-2 쉼표 꼴 접촉 카드 → friction_format
    d = stage(tmp, "s2")
    append_before_end(os.path.join(d, "deck.k"), contact % "0.1,0.0")
    write_json(d, "variables.json", [{"name": "fs", "param": "friction", "target": "contact:id:7", "bounds": [0.0, 1.0]}])
    write_json(d, "candidates.json", [{"values": {"fs": 0.3}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("S-2 쉼표 꼴 접촉 Card 2 → friction_format", rc, out, rep, d, "friction_format")
    # S-3 대소문자만 다른 두 재질 고르기 → mat_duplicate
    d = stage(tmp, "s3")
    write_json(d, "variables.json", [{"name": "m4", "param": "mat", "target": "pid:4", "choices": ["Mobile.STS304", "mobile.sts304"]}])
    write_json(d, "candidates.json", [{"values": {"m4": "Mobile.STS304"}}])
    write_cfg(d, bases=())
    shutil.copytree(os.path.join(REPO, "materials"), os.path.join(d, "materials"))
    rc, out, rep = run(binary, d)
    refused_pre("S-3 대소문자만 다른 두 고르기 → mat_duplicate", rc, out, rep, d, "mat_duplicate")
    # S-4 *CONSTRAINED_EXTRA_NODES 가 붙은 파트를 옮긴다 → follow_refused
    d = stage(tmp, "s4")
    append_before_end(os.path.join(d, "deck.k"), "*CONSTRAINED_EXTRA_NODES_NODE\n%10d%10d\n" % (6, 1))
    write_json(d, "variables.json", [{"name": "mv", "param": "move", "target": "pid:6", "direction": [0, 0, 1], "bounds": [-1, 1]}])
    write_json(d, "candidates.json", [{"values": {"mv": 0.5}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("S-4 *CONSTRAINED_EXTRA_NODES 가 붙은 PID 옮김 → follow_refused", rc, out, rep, d, "follow_refused")
    # S-5 rotate 는 재질 축 경고(rotate_axes)를 남긴다
    d = stage(tmp, "s5")
    write_json(d, "variables.json", [{"name": "r", "param": "rotate", "target": "pid:6", "axis": [0, 0, 1], "pivot": [0, 0, 0], "bounds": [-10, 10]}])
    write_json(d, "candidates.json", [{"values": {"r": 1.0}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    check("S-5 rotate → 보고 warnings 에 rotate_axes", rep is not None and any(w["kind"] == "rotate_axes" for w in rep.get("warnings", [])), (rc, out[-300:]))
    # S-6 같은 제목의 접촉 둘 → contact_ambiguous
    d = stage(tmp, "s6")
    append_before_end(os.path.join(d, "deck.k"), contact % "       0.1       0.0" + (contact % "       0.1       0.0").replace("         7BAT", "         9BAT"))
    write_json(d, "variables.json", [{"name": "fs", "param": "friction", "target": "contact:title:BAT_TO_HOUSING", "bounds": [0.0, 1.0]}])
    write_json(d, "candidates.json", [{"values": {"fs": 0.3}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("S-6 같은 제목의 접촉 둘 → contact_ambiguous", rc, out, rep, d, "contact_ambiguous")
    # S-7 인클루드 안의 질량 카드도 훑는다(flatten_includes: true) → add_mass_existing
    d = os.path.join(tmp, "s7")
    os.makedirs(d)
    box_deck(os.path.join(d, "deck.k"), [(1, 0, 1, 0, 1, 0, 1, 1)])
    append_before_end(os.path.join(d, "deck.k"), "*INCLUDE\ninc.k\n")
    write_lines(os.path.join(d, "inc.k"), ["*KEYWORD", "*ELEMENT_MASS_PART", "%8d%16s" % (1, "1.0e-6"), "*END"])
    write_json(d, "variables.json", [{"name": "m1", "param": "add_mass", "target": "pid:1", "bounds": [0.0, 1e-3]}])
    write_json(d, "candidates.json", [{"values": {"m1": 2e-6}}])
    write_cfg(d, bases=(), extra={"flatten_includes": "true"})
    rc, out, rep = run(binary, d)
    refused_pre("S-7 인클루드 안에 같은 PID 의 질량 카드 → add_mass_existing", rc, out, rep, d, "add_mass_existing")
    # S-8 인클루드가 있는데 flatten_includes 가 없다 → deck_includes
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    refused_pre("S-8 인클루드 + flatten_includes 없음 → deck_includes", rc, out, rep, d, "deck_includes")
    # S-9 · S-10 정의의 unit · baseline 이 기저와 다르다
    for tag, key, val, kind in (("s9", "unit", "m", "basis_unit"), ("s10", "baseline", 1.1, "basis_baseline")):
        d = stage(tmp, tag)
        v0 = dict(vars0[0])
        v0[key] = val
        write_json(d, "variables.json", [v0])
        write_json(d, "candidates.json", [{"values": {"rib_t": 1.2}}])
        write_cfg(d)
        rc, out, rep = run(binary, d)
        refused_pre("S-%s 정의의 %s 가 기저와 다르다 → %s" % (tag[1:], key, kind), rc, out, rep, d, kind)
    # S-11 기저의 deck.includes 가 덱의 인클루드 닫힘과 다르다 → basis_deck_includes
    d = stage(tmp, "s11")
    h = json.load(open(os.path.join(d, "basis.json"), encoding="utf-8"))
    h["deck"]["includes"] = [{"relpath": "missing.k", "sha256": "0" * 64}]
    write_json(d, "basis.json", h)
    write_json(d, "variables.json", [vars0[0]])
    write_json(d, "candidates.json", [{"values": {"rib_t": 1.2}}])
    write_cfg(d)
    rc, out, rep = run(binary, d)
    refused_pre("S-11 기저의 deck.includes 가 덱 인클루드 닫힘과 다르다 → basis_deck_includes", rc, out, rep, d, "basis_deck_includes")

    print("M 말뭉치(12-19)에서 나온 꼴")
    # M-1 번호 칸에 붙은 음수 x(LS-PrePost 꼴) — 옮긴 뒤 다시 쓰면 다른 칸이 띄어 리더가 자유형식으로 잘못 읽던 것(KFileReader 번호 칸 붙음 · applyfold 도)
    d = os.path.join(tmp, "m1")
    os.makedirs(d)
    nodes = box_deck(os.path.join(d, "deck.k"), [(1, -2, -1, 0, 1, -1e-19, 1, 1)])
    t, kw = [], None
    for ln in open(os.path.join(d, "deck.k")).read().split("\n"):   # 절점 줄에 TC 3 · RC 0 — 다시 쓴 줄에도 남아 토큰 수가 맞는다(그때 예전 리더가 잘못 읽었다)
        if ln.startswith("*"):
            kw = ln.strip()
        t.append(ln + "       3       0" if kw == "*NODE" and ln[:8].strip().isdigit() else ln)
    open(os.path.join(d, "deck.k"), "w", newline="\n").write("\n".join(t))
    write_json(d, "variables.json", [{"name": "mv", "param": "move", "target": "pid:1", "direction": [0, 0, 1], "bounds": [-1, 1]}])
    write_json(d, "candidates.json", [{"values": {"mv": 0.1}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    ok = rc == 0 and decks(d)
    if ok:
        got = read_deck(decks(d)[0])[0]
        ok = all(abs(got[n][2] - (nodes[n][2] + 0.1)) < 1e-6 and abs(got[n][0] - nodes[n][0]) < 1e-9 for n in nodes)
        ok = ok and any(l[8] == "-" for l in open(decks(d)[0]) if l[:8].strip().isdigit())   # 붙은 꼴이 실제로 있다
    check("M-1 x 가 번호 칸에 붙은 절점(음수 x 16 칸 꽉) → 옮긴 덱을 맞게 되읽는다(짓는다)", ok, out[-400:])
    # M-2 처음부터 축퇴한 요소(teardrop 끝 — 절점은 여덟이나 자리가 겹쳐 부피 0)는 강체 이동의 반올림으로 「새로 뒤집힌 솔리드」 가 아니다 · 처음부터 납작한 요소는
    #     셈 밖에서 빼고 그 수만 싣는다(사용자 결정 12-19 물음 6)
    d = os.path.join(tmp, "m2")
    os.makedirs(d)
    shutil.copy(os.path.join(REPO, "examples", "teardrop", "teardrop_mapped.k"), os.path.join(d, "deck.k"))
    write_json(d, "variables.json", [{"name": "mv", "param": "move", "target": "pid:1", "direction": [0, 0, 1], "bounds": [-1, 1]}])
    write_json(d, "candidates.json", [{"values": {"mv": 0.1}}])
    write_cfg(d, bases=())
    rc, out, rep = run(binary, d)
    row = ((rep or {}).get("candidates") or [{}])[0]
    q = row.get("quality") or {}
    check("M-2 teardrop(부피 0 끝) 강체 이동 → 짓는다 · 뒤집힘 0 · 처음부터 납작한 요소 수(quality.flat)를 싣는다",
          rc == 0 and row.get("state") == "built" and q.get("inverted") == 0 and (q.get("flat") or 0) > 0, (rc, q, (row.get("why") or "")[:300]))


if __name__ == "__main__":
    sys.exit(main())
