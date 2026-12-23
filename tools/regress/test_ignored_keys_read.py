#!/usr/bin/env python3
# D12 경고가 드러낸 「문서엔 있는데 op 이 말없이 버리던 키」 를 이제 읽어 산출이 그 값대로 바뀌는지 보는 회귀 시험
"""무시하던 키를 읽는다 (2026-12-03 · 사용자 결정 「모두 읽게 고친다」).

왜 이 시험이 있나.

  D12(모르는 키 경고)를 넣고 보니 카탈로그 · 도움말 · 예제가 적는 키 몇이 op 에서 말없이 버려지고 있었다. 이 시험은 키마다 값이 산출을
  바꾸는지(예전 판과 다른지) · D12 경고가 그 키에 더는 나오지 않는지를 본다.

무엇을 보나.
  K-1 단독 refine · elform · bend · formstrain 의 target_pids — 세 파트 가운데 [1, 3] 만 고친다(예전엔 모든 파트 · D12 경고 한 줄).
      target_pid 에 목록을 줘도 같다(예전엔 std::stoi 가 실패해 0 = 모든 파트). 단독 산출 == assemble 산출(같은 값 읽기 함수).
      (블록 목록은 K-7 — 2026-12-03 둘째 묶음부터 읽는다)
  K-2 단독 formstrain · bend 의 dynain_embed: true — 초기 카드가 <output>.k 안에 들고 .dynain · *INCLUDE 가 없다(예전엔 늘 .dynain).
      false · 생략은 그대로(.dynain + *INCLUDE). 단독 산출 == assemble 산출 · D12 경고 없음
  K-3 battery swelling.enabled — 적은 값이 이긴다: mode: swell 에 false 면 열팽창 카드(*MAT_ADD_THERMAL_EXPANSION ·
      *LOAD_THERMAL_*)가 없고 phase 2 에 false 면 *INITIAL_STRAIN_SOLID 가 없다(예전엔 둘 다 늘 켰다). true · 생략은 예전과 같은 덱.
      스웰링 덱이 없는 설정(phase 1 · dent)에 true 면 경고 한 줄 · 덱은 생략과 같다. D12 경고 없음
  K-4 battery wound: 아래 layer_gap_frac — 읽는다(권취 스웰 예제 아홉이 그 자리에 적는다 · 예전엔 버려 0). 맨 위에 적은 것과 같은 덱 ·
      둘 다 다른 값이면 wound: 쪽 + 경고 한 줄 · 같은 값이면 경고 없음 · D12 경고 없음
  K-5 단독 convert 의 target_pids · target_pid 목록 — [1, 3] 만 HEX20(예전엔 target_pids 를 D12 경고와 함께 버리고 target_pid 목록은
      stoi 실패 0 = 모든 파트) · 단독 == assemble · D12 경고 없음
  K-6 다른 단독 op 의 dynain_embed — 초기응력을 내는 indent(stress: true) · warpage(prestress) · offset(dual_offset) · wrap 이 true 면
      카드를 <output>.k 안에 · .dynain · *INCLUDE 없음(예전엔 늘 .dynain) · false 는 그대로 · 응력을 내지 않는 restack 은 어느 쪽이든
      .dynain 없음 · D12 경고 없음
  K-7 ★target_pids 블록 목록(값이 빈 키 아래 「- N」 줄) — 단독(refine · elform · convert · bend · formstrain)과 assemble 이 모두 읽는다
      (예전엔 단독은 「블록 목록은 읽지 않는다」 경고 · assemble 은 말없이 버려 모든 파트). 대시가 키 열과 같은 꼴 · 「- 1-2」 범위 ·
      주석도 · 정말 빈 값(항목 없음)이면 단독은 「값이 비었다」 경고 한 줄 · 단독 == assemble

usage: test_ignored_keys_read.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def cubes(n=3):
    """떨어진 육면체 n 개 — PID 마다 하나 · 섹션 · 재질도 PID 마다(elform 이 섹션을 바꿔도 남의 파트에 닿지 않게)."""
    nodes, els, nid = [], [], 0
    for p in range(1, n + 1):
        base = nid
        for z in (0, 1):
            for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
                nid += 1
                nodes.append((nid, (p - 1) * 2.0 + x, y, z))
        els.append((p, p, [base + i for i in range(1, 9)]))
    s = "*KEYWORD\n*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % t for t in nodes)
    s += "*ELEMENT_SOLID\n" + "".join("%8d%8d" % (e, p) + "".join("%8d" % x for x in ns) + "\n" for e, p, ns in els)
    for p in range(1, n + 1):
        s += "*PART\nP%d\n%10d%10d%10d\n" % (p, p, p, 1)
        s += "*SECTION_SOLID\n%10d%10d\n" % (p, 1)
    s += "*MAT_ELASTIC\n%10d%10.3e%10.1f%10.2f\n*END\n" % (1, 7.85e-9, 210000.0, 0.3)
    return s


def bent3():
    """formstrain 예제 덱(ㄱ 자로 꺾인 셸 판)을 세 벌 — PID 1 · 2 · 3, 번호는 1000 씩 띄운다."""
    src = read(os.path.join(REPO, "examples", "formstrain", "bent_shell.k"))
    nodes, els, kw = [], [], None
    for l in src.splitlines():
        if l.startswith("*"):
            kw = l.strip()
            continue
        if l.startswith("$") or not l.strip():
            continue
        t = l.split()
        if kw == "*NODE":
            nodes.append((int(t[0]), float(t[1]), float(t[2]), float(t[3])))
        elif kw == "*ELEMENT_SHELL":
            els.append([int(x) for x in t])
    out = "*KEYWORD\n*NODE\n"
    for c in range(3):
        out += "".join("%8d%16.6f%16.6f%16.6f\n" % (n + 1000 * c, x + 10 * c, y, z) for n, x, y, z in nodes)
    out += "*ELEMENT_SHELL\n"
    for c in range(3):
        out += "".join("%8d%8d" % (e[0] + 1000 * c, c + 1) + "".join("%8d" % (x + 1000 * c) for x in e[2:6]) + "\n" for e in els)
    for c in range(3):
        out += "*PART\nBent %d\n%10d%10d%10d\n" % (c + 1, c + 1, 1, 1)
    return out + src[src.index("*SECTION_SHELL"):]


def blocks(path):
    """{키워드: [데이터 줄]} — 주석 줄은 뺀다."""
    out, kw = {}, None
    for l in read(path).splitlines():
        if l.startswith("*"):
            kw = l.strip().split()[0]
            out.setdefault(kw, [])
            continue
        if kw and l.strip() and not l.startswith("$"):
            out[kw].append(l)
    return out


def solids(path):
    """[(PID, 절점 수)] — 한 줄 꼴(eid pid n1..n8)과 머리 줄(eid pid) + 절점 두 줄 꼴(HEX20 — `_H20` 블록 · 2026-12-23)을 읽는다."""
    b = blocks(path)
    out, rows, i = [], b.get("*ELEMENT_SOLID", []) + b.get("*ELEMENT_SOLID_H20", []), 0
    while i < len(rows):
        t = rows[i].split()
        if len(t) == 2:
            out.append((int(t[1]), 20))
            i += 3
        else:
            out.append((int(t[1]), len(t) - 2))
            i += 1
    return out


def solid_counts(path):
    cnt = {}
    for pid, _n in solids(path):
        cnt[pid] = cnt.get(pid, 0) + 1
    return cnt


def nodes_of(path):
    """번호 → 좌표(맨 8 · 16 칸 고정 폭)."""
    return {int(l[:8]): tuple(float(l[8 + 16 * k:24 + 16 * k]) for k in range(3)) for l in blocks(path).get("*NODE", [])}


def strain_shell_eids(path):
    """formstrain 이 쓴 셸 초기 카드(*INITIAL_STRESS_SHELL — EPS 칸에 소성 변형률)의 카드 1 EID — 「eid nplane nthick ...」 줄
    (칸 여덟 · 둘째 칸 1 · 셋째 칸 2)."""
    eids, kw = [], None
    for l in read(path).splitlines():
        if l.startswith("*"):
            kw = l.strip()
            continue
        if kw and kw.startswith("*INITIAL_STRESS_SHELL") and not l.startswith("$"):
            t = l.split()
            if len(t) == 8 and t[1] == "1" and t[2] == "2":
                eids.append(int(t[0]))
    return eids


def no_unknown(out, key):
    return ("모르는 키 %s " % key) not in out and ("모르는 키 %s\n" % key) not in out


def body(path):
    """$ 주석 줄을 뺀 덱 — 단독 · assemble 산출을 견준다(머리 주석에 경로 · 명령 이름이 들어간다)."""
    return [l for l in read(path).splitlines() if not l.startswith("$")]


def k1_target_pids(binary, root):
    print("[K-1 단독 target_pids — refine · elform · bend · formstrain]")
    d = os.path.join(root, "k1")
    os.makedirs(d)
    write(os.path.join(d, "cubes.k"), cubes())
    write(os.path.join(d, "bent3.k"), bent3())
    cases = {
        "refine": "ratio: 2\n",
        "elform": "target_elform: hex20\n",
        "bend": "plane: xy\nmode: deform\nsource: formula\nexpression: \"0.1*x1\"\n",
        "formstrain": "",
    }
    model = {"refine": "cubes.k", "elform": "cubes.k", "bend": "cubes.k", "formstrain": "bent3.k"}
    for op, keys in cases.items():
        for key in ("target_pids", "target_pid"):
            tag = "%s_%s" % (op, key)
            write(os.path.join(d, tag + ".yaml"), "model: %s\noutput: %s_out.k\n%s: [1, 3]\n%s" % (model[op], tag, key, keys))
            rc, out = run(binary, d, op, tag + ".yaml")
            deck = os.path.join(d, tag + "_out.k")
            ok = rc == 0 and os.path.exists(deck)
            if op == "refine":
                got = solid_counts(deck) if ok else {}
                check("★%s %s: [1, 3] — 파트 1 · 3 만 8 개로 나뉘고 파트 2 는 1 개(예전엔 셋 다 8)" % (op, key),
                      got == {1: 8, 2: 1, 3: 8}, (rc, got, out[-300:]))
            elif op == "elform":
                sol = solids(deck) if ok else []
                twenty = sorted(p for p, n in sol if n == 20)
                eight = sorted(p for p, n in sol if n == 8)
                check("★%s %s: [1, 3] — 파트 1 · 3 은 HEX20(세 줄 꼴) · 파트 2 는 HEX8 그대로(예전엔 셋 다 HEX20)" % (op, key),
                      twenty == [1, 3] and eight == [2], (rc, twenty, eight, out[-300:]))
            elif op == "bend":
                before, after = nodes_of(os.path.join(d, "cubes.k")), (nodes_of(deck) if ok else {})
                moved = sorted({(n - 1) // 8 + 1 for n in before if n in after and after[n] != before[n]})
                check("★%s %s: [1, 3] — 파트 1 · 3 의 절점만 움직인다(파트 2 그대로 · 예전엔 셋 다)" % (op, key),
                      moved == [1, 3], (rc, moved, out[-300:]))
            else:
                dyn = os.path.join(d, tag + "_out.dynain")
                parts = sorted({e // 1000 + 1 for e in strain_shell_eids(dyn)}) if os.path.exists(dyn) else []
                check("★%s %s: [1, 3] — 셸 초기 카드(EPS)는 파트 1 · 3 의 요소뿐(예전엔 셋 다)" % (op, key),
                      rc == 0 and parts == [1, 3], (rc, parts, out[-300:]))
            check("%s %s — D12 「모르는 키 target_pids」 경고가 없다" % (op, key), no_unknown(out, "target_pids"), out[-300:])
        # 단독 == assemble — 같은 값 읽기 함수(AssemblyConfigReader::parsePidValue)와 같은 PID 마다 펼치기. 산출 이름이 같아야
        #   덱 안의 *INCLUDE 이름도 같다 — assemble 은 아래 폴더에서 같은 이름으로 쓴다
        a = os.path.join(d, "asm_" + op)
        os.makedirs(a)
        shutil.copy(os.path.join(d, model[op]), a)
        tag = "%s_target_pids" % op
        write(os.path.join(a, "a.yaml"), "base_model: %s\noutput: %s_out\noperations:\n  - type: %s\n    target_pids: [1, 3]\n%s"
              % (model[op], tag, op, "".join("    " + l + "\n" for l in keys.splitlines())))
        rc, out = run(binary, a, "assemble", "a.yaml")
        same = rc == 0 and body(os.path.join(a, tag + "_out.k")) == body(os.path.join(d, tag + "_out.k"))
        check("%s — 단독 산출 덱이 assemble 산출 덱과 같다(주석 줄 빼고)" % op, same, (rc, out[-300:]))


def k2_dynain_embed(binary, root):
    print("[K-2 단독 dynain_embed — formstrain · bend]")
    d = os.path.join(root, "k2")
    os.makedirs(d)
    write(os.path.join(d, "bent3.k"), bent3())
    write(os.path.join(d, "cubes.k"), cubes())
    spec = {"formstrain": ("bent3.k", "*INITIAL_STRESS_SHELL", ""),
            "bend": ("cubes.k", "*INITIAL_STRESS_SOLID",
                     "target_pid: 1\nplane: xy\nmode: deform\nsource: formula\nexpression: \"0.1*x1*x1\"\n")}
    for op, (model, card, keys) in spec.items():
        mat = "material:\n  E: 210000\n  nu: 0.3\n" if op == "bend" else ""
        for embed in ("true", "false", None):
            tag = "%s_%s" % (op, embed or "none")
            write(os.path.join(d, tag + ".yaml"), "model: %s\noutput: %s\n%s%s%s"
                  % (model, tag, mat, "" if embed is None else "dynain_embed: %s\n" % embed, keys))
            rc, out = run(binary, d, op, tag + ".yaml")
            deck, dyn = os.path.join(d, tag + ".k"), os.path.join(d, tag + ".dynain")
            text = read(deck) if rc == 0 and os.path.exists(deck) else ""
            if embed == "true":
                check("★%s dynain_embed: true — %s 이 덱 안 · .dynain 없음 · *INCLUDE 없음(예전엔 .dynain 을 따로)" % (op, card),
                      rc == 0 and card in text and not os.path.exists(dyn) and "*INCLUDE" not in text,
                      (rc, card in text, os.path.exists(dyn), out[-300:]))
                check("%s dynain_embed — D12 「모르는 키」 경고가 없다" % op, "모르는 키" not in out, out[-300:])
            else:
                check("%s dynain_embed: %s — 그대로 .dynain + 덱의 *INCLUDE %s.dynain" % (op, embed or "(생략)", tag),
                      rc == 0 and os.path.exists(dyn) and card in read(dyn) and (tag + ".dynain") in text and card not in text,
                      (rc, os.path.exists(dyn), out[-300:]))
        a = os.path.join(d, "asm_" + op)
        os.makedirs(a)
        shutil.copy(os.path.join(d, model), a)
        tag = "%s_true" % op
        write(os.path.join(a, "a.yaml"), "base_model: %s\noutput: %s\n%sdynain_embed: true\noperations:\n  - type: %s\n%s"
              % (model, tag, mat, op, "".join("    " + l + "\n" for l in keys.splitlines())))
        rc, out = run(binary, a, "assemble", "a.yaml")
        same = rc == 0 and body(os.path.join(a, tag + ".k")) == body(os.path.join(d, tag + ".k"))
        check("%s dynain_embed: true — 단독 덱이 assemble 덱과 같다(주석 줄 빼고)" % op, same, (rc, out[-300:]))


def battery_cfg(out, phase=1, mode="swell", enabled=None):
    """적층 swell 예제(examples/battery/swell/stacked/stacked_swell.yaml)를 tier -1 로 — 덱 하나 몇 초."""
    src = read(os.path.join(REPO, "examples", "battery", "swell", "stacked", "stacked_swell.yaml"))
    lines = []
    for l in src.splitlines():
        if l.startswith("output:"):
            l = "output: " + out
        elif l.startswith("tier:"):
            l = "tier: -1"
        elif l.startswith("phase:"):
            l = "phase: %d" % phase
        elif l.startswith("mode:"):
            l = "mode: " + mode
        lines.append(l)
        if l.startswith("swelling:") and enabled is not None:
            lines.append("  enabled: %s" % enabled)
    return "\n".join(lines) + "\n"


def k3_swelling_enabled(binary, root):
    print("[K-3 battery swelling.enabled]")
    d = os.path.join(root, "k3")
    os.makedirs(d)
    decks = {}
    for tag, phase, mode, en in (("sw_none", 1, "swell", None), ("sw_on", 1, "swell", "true"), ("sw_off", 1, "swell", "false"),
                                 ("p2_none", 2, "dent", None), ("p2_off", 2, "dent", "false"),
                                 ("dn_none", 1, "dent", None), ("dn_on", 1, "dent", "true")):
        write(os.path.join(d, tag + ".yaml"), battery_cfg(tag, phase, mode, en))
        rc, out = run(binary, d, "battery", tag + ".yaml")
        deck = os.path.join(d, "%s_tier-1_phase%d.k" % (tag, phase))
        text = read(deck) if rc == 0 and os.path.exists(deck) else ""
        decks[tag] = (rc, out, text)
        check("%s — rc 0 · D12 「모르는 키 enabled」 경고 없음" % tag, rc == 0 and text and "모르는 키 enabled" not in out,
              (rc, out[-300:]))

    def thermal(t):
        return t.count("*MAT_ADD_THERMAL_EXPANSION") + t.count("*LOAD_THERMAL")

    def same(a, b):
        return [l.replace(a, "X") for l in decks[a][2].splitlines()] == [l.replace(b, "X") for l in decks[b][2].splitlines()]
    check("swell · 생략 — 열팽창 카드가 있다(자동 켜기 · 예전과 같다)", thermal(decks["sw_none"][2]) > 0, thermal(decks["sw_none"][2]))
    check("swell · enabled: true — 생략과 같은 덱(이름만 다르다)", same("sw_none", "sw_on"))
    check("★swell · enabled: false — 열팽창 카드가 없다(예전엔 늘 켰다)", thermal(decks["sw_off"][2]) == 0 and decks["sw_none"][2],
          thermal(decks["sw_off"][2]))
    n_none = decks["p2_none"][2].count("*INITIAL_STRAIN_SOLID")
    n_off = decks["p2_off"][2].count("*INITIAL_STRAIN_SOLID")
    check("★phase 2 · enabled: false — *INITIAL_STRAIN_SOLID 없음(생략은 %d 개 · 예전엔 false 여도 같았다)" % n_none,
          n_none > 0 and n_off == 0, (n_none, n_off))
    warn = "swelling.enabled: true 는 phase 2 나 mode: swell 덱에서만 쓰인다"
    check("phase 1 · dent · enabled: true — 「%s」 경고 한 줄 · 덱은 생략과 같다" % warn[:24],
          decks["dn_on"][1].count(warn) == 1 and warn not in decks["dn_none"][1] and same("dn_none", "dn_on"),
          decks["dn_on"][1][-300:])


def wound_cfg(out, top=None, wound="0.1"):
    """권취 스웰 예제(examples/battery/swell/wound/wound_swell_small.yaml — wound: 아래 layer_gap_frac: 0.1)를 tier -1 로."""
    src = read(os.path.join(REPO, "examples", "battery", "swell", "wound", "wound_swell_small.yaml"))
    lines = []
    for l in src.splitlines():
        if l.startswith("output:"):
            l = "output: " + out
        elif l.startswith("tier:"):
            l = "tier: -1"
        elif l.strip().startswith("layer_gap_frac:"):
            if wound is None:
                continue
            l = "  layer_gap_frac: " + wound
        lines.append(l)
    if top is not None:
        lines.append("layer_gap_frac: " + top)
    return "\n".join(lines) + "\n"


def zspan(path):
    zs = [float(l[40:56]) for l in node_lines(path)]
    return round(max(zs) - min(zs), 6) if zs else 0.0


def node_lines(path):
    out, kw = [], None
    for l in open(path, encoding="utf-8", errors="replace"):
        if l.startswith("*"):
            kw = l.strip()
            continue
        if kw == "*NODE" and l.strip() and not l.startswith("$"):
            out.append(l)
    return out


def k4_layer_gap(binary, root):
    print("[K-4 battery wound: 아래 layer_gap_frac]")
    d = os.path.join(root, "k4")
    os.makedirs(d)
    res = {}
    for tag, top, wound in (("w_ex", None, "0.1"), ("w_none", None, None), ("w_top", "0.1", None),
                            ("w_both", "0.3", "0.1"), ("w_same", "0.1", "0.1")):
        write(os.path.join(d, tag + ".yaml"), wound_cfg(tag, top, wound))
        rc, out = run(binary, d, "battery", tag + ".yaml")
        deck = os.path.join(d, tag + "_tier-1_phase1.k")
        ok = rc == 0 and os.path.exists(deck)
        res[tag] = (rc, out, deck if ok else None)
        check("%s — rc 0 · D12 「모르는 키 layer_gap_frac」 경고 없음" % tag, ok and "모르는 키 layer_gap_frac" not in out, (rc, out[-300:]))

    def same(a, b):
        return res[a][2] and res[b][2] and node_lines(res[a][2]) == node_lines(res[b][2])
    if res["w_ex"][2] and res["w_none"][2]:
        z_ex, z_none = zspan(res["w_ex"][2]), zspan(res["w_none"][2])
        check("★예제 그대로(wound: 아래 0.1) — 감은 층 사이가 벌어져 두께가 늘었다(%.4g > 키 없음 %.4g · 예전엔 같았다)" % (z_ex, z_none),
              z_ex > z_none + 1e-3, (z_ex, z_none))
    check("맨 위 layer_gap_frac: 0.1 — wound: 아래 0.1 과 같은 절점", same("w_ex", "w_top"))
    warn = "layer_gap_frac 을 맨 위(0.3)와 wound: 아래(0.1) 둘 다 다른 값으로 적었다 — wound: 아래 값 0.1 를 쓴다"
    check("둘 다 다른 값(맨 위 0.3 · wound: 0.1) — wound: 쪽 · 「%s」 경고 한 줄" % warn[:30],
          same("w_ex", "w_both") and res["w_both"][1].count(warn) == 1, res["w_both"][1][-300:])
    check("둘 다 같은 값 — 경고 없음 · 같은 절점", same("w_ex", "w_same") and "layer_gap_frac 을 맨 위" not in res["w_same"][1],
          res["w_same"][1][-300:])


def k5_convert_target_pids(binary, root):
    print("[K-5 단독 convert target_pids]")
    d = os.path.join(root, "k5")
    os.makedirs(d)
    write(os.path.join(d, "cubes.k"), cubes())
    for key in ("target_pids", "target_pid"):
        tag = "cv_" + key
        write(os.path.join(d, tag + ".yaml"), "model: cubes.k\noutput: %s_out.k\n%s: [1, 3]\nconvert_type: hex20\n" % (tag, key))
        rc, out = run(binary, d, "convert", tag + ".yaml")
        deck = os.path.join(d, tag + "_out.k")
        sol = solids(deck) if rc == 0 and os.path.exists(deck) else []
        twenty = sorted(p for p, n in sol if n == 20)
        eight = sorted(p for p, n in sol if n == 8)
        check("★convert %s: [1, 3] — 파트 1 · 3 은 HEX20 · 파트 2 는 HEX8 그대로(예전엔 셋 다 HEX20)" % key,
              rc == 0 and twenty == [1, 3] and eight == [2], (rc, twenty, eight, out[-300:]))
        check("convert %s — D12 「모르는 키 target_pids」 경고가 없다" % key, no_unknown(out, "target_pids"), out[-300:])
    a = os.path.join(d, "asm")
    os.makedirs(a)
    shutil.copy(os.path.join(d, "cubes.k"), a)
    write(os.path.join(a, "a.yaml"), "base_model: cubes.k\noutput: cv_target_pids_out\noperations:\n  - type: hex20\n"
                                     "    target_pids: [1, 3]\n")
    rc, out = run(binary, a, "assemble", "a.yaml")
    check("convert — 단독 산출 덱이 assemble 산출 덱과 같다(주석 줄 빼고)",
          rc == 0 and body(os.path.join(a, "cv_target_pids_out.k")) == body(os.path.join(d, "cv_target_pids_out.k")), (rc, out[-300:]))


def warp_plate():
    """두 층 솔리드 판 20 × 10 × 2(요소 2 × 2 × 1 씩 · 10 × 5 × 2) — generate box 덱."""
    nodes, els = [], []
    nid = 0
    idx = {}
    for k in range(3):
        for j in range(6):
            for i in range(11):
                nid += 1
                idx[(i, j, k)] = nid
                nodes.append((nid, 2.0 * i, 2.0 * j, 1.0 * k))
    e = 0
    for k in range(2):
        for j in range(5):
            for i in range(10):
                e += 1
                c = [idx[(i, j, k)], idx[(i + 1, j, k)], idx[(i + 1, j + 1, k)], idx[(i, j + 1, k)]]
                c += [idx[(i, j, k + 1)], idx[(i + 1, j, k + 1)], idx[(i + 1, j + 1, k + 1)], idx[(i, j + 1, k + 1)]]
                els.append((e, c))
    s = "*KEYWORD\n*NODE\n" + "".join("%8d%16.6f%16.6f%16.6f\n" % t for t in nodes)
    s += "*ELEMENT_SOLID\n" + "".join("%8d%8d" % (e, 1) + "".join("%8d" % x for x in c) + "\n" for e, c in els)
    s += "*PART\nPLATE\n%10d%10d%10d\n*SECTION_SOLID\n%10d%10d\n" % (1, 1, 1, 1, 1)
    return s + "*MAT_ELASTIC\n%10d%10.3e%10.1f%10.2f\n*END\n" % (1, 7.85e-9, 210000.0, 0.3)


def shell_plate():
    L = ["*KEYWORD", "*NODE"]
    for j in range(6):
        for i in range(11):
            L.append("%8d%16.6f%16.6f%16.6f" % (j * 11 + i + 1, 2.0 * i, 2.0 * j, 0.0))
    L.append("*ELEMENT_SHELL")
    e = 0
    for j in range(5):
        for i in range(10):
            e += 1
            n = [j * 11 + i + 1, j * 11 + i + 2, (j + 1) * 11 + i + 2, (j + 1) * 11 + i + 1]
            L.append("%8d%8d" % (e, 1) + "".join("%8d" % x for x in n))
    L += ["*PART", "SHELL", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f%10.3f%10.3f%10.3f" % (1, 1, 1, 1),
          "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    return "\n".join(L) + "\n"


def k6_dynain_embed_others(binary, root):
    print("[K-6 다른 단독 op 의 dynain_embed — indent · warpage · offset · wrap · restack]")
    d = os.path.join(root, "k6")
    os.makedirs(d)
    write(os.path.join(d, "plate.k"), warp_plate())
    write(os.path.join(d, "sh.k"), shell_plate())
    shutil.copy(os.path.join(REPO, "examples", "wrap", "cylinder_2layer.k"), d)
    write(os.path.join(d, "w.dat"), "\n".join(" ".join("%.6f" % (0.1 * (j / 6.0) ** 2) for j in range(7)) for _ in range(5)) + "\n")
    mat = "material:\n  E: 210000\n  nu: 0.3\n"
    card = "  *MAT_ELASTIC\n  $#     mid        ro         e        pr\n       @MID@  7.85E-09  2.10E+05       0.3\n"
    spec = {
        "indent": ("plate.k", "*INITIAL_STRESS_SOLID", "target_pid: 1\nplane: xy\ndirection: -z\ndepth: 0.5\nr1: 0.5\nr2: 1.0\n"
                   "bottom_ratio: 0.0\nstress: true\nshape:\n  type: polygon\n  points:\n    - [6, 3]\n    - [12, 3]\n    - [12, 7]\n"
                   "    - [6, 7]\n"),
        "warpage": ("plate.k", "*INITIAL_STRESS_SOLID", "target_pid: 1\ndat_file: w.dat\nplane: xy\ndeflection_axis: \"+z\"\nunit: mm\n"
                    "mode: prestress\n"),
        "offset": ("sh.k", "*INITIAL_STRESS_SOLID", "source_pid: 1\nelement_type: solid\nthickness: 1.0\nnum_layers: 1\n"
                   "offset_direction: +normal\nprestress_mode: dual_offset\ninner_offset: -0.5\nouter_offset: 0.5\nnew_pid: 10\n"
                   "material_card: |\n" + card),
        "wrap": ("cylinder_2layer.k", "*INITIAL_STRESS_SOLID", "target_pid: [1, 2]\naxis: z\ntension: 100.0\n"),
    }
    for op, (model, kw, keys) in spec.items():
        for embed in ("true", "false"):
            tag = "%s_%s" % (op, embed)
            write(os.path.join(d, tag + ".yaml"), "model: %s\noutput: %s\n%sdynain_embed: %s\n%s" % (model, tag, mat, embed, keys))
            rc, out = run(binary, d, op, tag + ".yaml")
            deck, dyn = os.path.join(d, tag + ".k"), os.path.join(d, tag + ".dynain")
            text = read(deck) if rc == 0 and os.path.exists(deck) else ""
            if embed == "true":
                check("★%s dynain_embed: true — %s 이 덱 안 · .dynain 없음 · *INCLUDE 없음(예전엔 .dynain 을 따로)" % (op, kw),
                      rc == 0 and kw in text and not os.path.exists(dyn) and "*INCLUDE" not in text,
                      (rc, kw in text, os.path.exists(dyn), out[-300:]))
                check("%s dynain_embed — D12 「모르는 키」 경고가 없다" % op, "모르는 키" not in out, out[-300:])
            else:
                check("%s dynain_embed: false — 그대로 .dynain + 덱의 *INCLUDE %s.dynain" % (op, tag),
                      rc == 0 and os.path.exists(dyn) and kw in read(dyn) and (tag + ".dynain") in text and kw not in text,
                      (rc, os.path.exists(dyn), out[-300:]))
    # 응력을 내지 않는 op — 읽어도 쓸 것이 없다(어느 쪽이든 .dynain 없음 · 같은 덱)
    rs = ("target_pid: 1\ndirection: z\nelement_type: solid\nlayers:\n  - thickness: 1.0\n    material_card: |\n      *MAT_ELASTIC\n"
          "      $#     mid        ro         e        pr\n          MID001  7.85E-09  2.10E+05       0.3\n  - thickness: 1.0\n"
          "    material_card: |\n      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n          MID002  7.85E-09  2.10E+05       0.3\n")
    outs = {}
    for embed in ("true", "false"):
        tag = "restack_" + embed
        write(os.path.join(d, tag + ".yaml"), "model: plate.k\noutput: rs\n%sdynain_embed: %s\n%s" % (mat, embed, rs))
        rc, out = run(binary, d, "restack", tag + ".yaml")
        outs[embed] = (rc, read(os.path.join(d, "rs.k")) if rc == 0 else "", os.path.exists(os.path.join(d, "rs.dynain")), out)
    check("restack(응력 없음) — dynain_embed true · false 둘 다 rc 0 · 같은 덱 · .dynain 없음 · D12 경고 없음",
          outs["true"][0] == 0 and outs["false"][0] == 0 and outs["true"][1] == outs["false"][1] and not outs["true"][2]
          and not outs["false"][2] and "모르는 키" not in outs["true"][3], [(v[0], v[2], v[3][-200:]) for v in outs.values()])


def outputs(d, stem, rename=None):
    """덱 · (있으면) .dynain 의 $ 주석 뺀 줄 — rename 을 주면 stem 글자를 그것으로 바꿔 견준다(*INCLUDE 이름)."""
    out = []
    for ext in (".k", ".dynain"):
        p = os.path.join(d, stem + ext)
        if os.path.exists(p):
            out.append([l.replace(stem, rename) if rename else l for l in body(p)])
        else:
            out.append(None)
    return out


def k7_block_list(binary, root):
    print("[K-7 target_pids 블록 목록 — 단독 · assemble]")
    d = os.path.join(root, "k7")
    os.makedirs(d)
    write(os.path.join(d, "cubes.k"), cubes())
    write(os.path.join(d, "bent3.k"), bent3())
    forms = {
        "들여쓴 대시": "target_pids:\n  - 1\n  - 3\n",
        "키 열의 대시 · 주석": "target_pids:   # 블록\n- 1   # 첫째\n- \"3\"\n",
        "범위 항목": "target_pids:\n  - 1\n  - 3-3\n",
    }
    for fname, blk in forms.items():
        write(os.path.join(d, "r.yaml"), "model: cubes.k\noutput: r_out.k\n%sratio: 2\n" % blk)
        rc, out = run(binary, d, "refine", "r.yaml")
        got = solid_counts(os.path.join(d, "r_out.k")) if rc == 0 else {}
        check("★단독 refine 블록 목록(%s) — 파트 1 · 3 만 8 개(예전엔 「블록 목록은 읽지 않는다」 경고 · 모든 파트) · 경고 없음" % fname,
              got == {1: 8, 2: 1, 3: 8} and "값이 비었다" not in out and "모르는 키" not in out, (rc, got, out[-300:]))
    cases = {
        "elform": ("cubes.k", "target_elform: hex20\n"),
        "hex20": ("cubes.k", ""),
        "bend": ("cubes.k", "plane: xy\nmode: deform\nsource: formula\nexpression: \"0.1*x1\"\n"),
        "formstrain": ("bent3.k", ""),
        "refine": ("cubes.k", "ratio: 2\n"),
    }
    for op, (model, keys) in cases.items():
        cmd = "convert" if op == "hex20" else op
        extra = "convert_type: hex20\n" if op == "hex20" else ""
        tag = "blk_" + op
        write(os.path.join(d, tag + ".yaml"), "model: %s\noutput: %s_out.k\ntarget_pids:\n  - 1\n  - 3\n%s%s" % (model, tag, extra, keys))
        rc1, out1 = run(binary, d, cmd, tag + ".yaml")
        write(os.path.join(d, tag + "_flow.yaml"), "model: %s\noutput: %s_flow_out.k\ntarget_pids: [1, 3]\n%s%s" % (model, tag, extra, keys))
        rc2, _ = run(binary, d, cmd, tag + "_flow.yaml")
        same = rc1 == 0 and rc2 == 0 and outputs(d, tag + "_out") == outputs(d, tag + "_flow_out", tag + "_out")
        check("단독 %s 블록 목록 == 한 줄 [1, 3] (같은 덱 · 같은 .dynain)" % cmd, same, (rc1, rc2, out1[-300:]))
        a = os.path.join(d, "asm_" + op)
        os.makedirs(a)
        shutil.copy(os.path.join(d, model), a)
        write(os.path.join(a, "a.yaml"), "base_model: %s\noutput: %s_out\noperations:\n  - type: %s\n    target_pids:\n      - 1\n"
              "      - 3\n%s" % (model, tag, op, "".join("    " + l + "\n" for l in keys.splitlines())))
        rc, out = run(binary, a, "assemble", "a.yaml")
        check("★assemble %s 블록 목록 — 단독 블록 목록 산출과 같은 덱 · .dynain(예전엔 말없이 버려 모든 파트)" % op,
              rc == 0 and outputs(a, tag + "_out") == outputs(d, tag + "_out"), (rc, out[-300:]))
    # 정말 빈 값 — 항목이 없다
    write(os.path.join(d, "empty.yaml"), "model: cubes.k\noutput: e_out.k\ntarget_pids:\nratio: 2\n")
    rc, out = run(binary, d, "refine", "empty.yaml")
    check("단독 refine target_pids 빈 값(항목 없음) — 「target_pids 값이 비었다」 경고 한 줄", out.count("target_pids 값이 비었다") == 1,
          (rc, out[-300:]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="ikr_")
    try:
        k1_target_pids(binary, root)
        k2_dynain_embed(binary, root)
        k3_swelling_enabled(binary, root)
        k4_layer_gap(binary, root)
        k5_convert_target_pids(binary, root)
        k6_dynain_embed_others(binary, root)
        k7_block_list(binary, root)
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
