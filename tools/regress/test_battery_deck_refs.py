#!/usr/bin/env python3
# battery 덱이 모드 · 선택마다 없는 재질 · 섹션 · 세트를 가리키지 않는지 info --strict 로 재는 회귀 시험
"""battery 덱의 참조 (2026-11-22 · 3차 5판 L-07).

왜 이 시험이 있나.

  적층(stacked) 기본 설정 덱 둘이 LS-DYNA 가 멈추는 참조를 rc 0 으로 냈다.
  - 전해질 PART(13)가 공기주머니 모드에서만 쓰는 MID 8 을 가리켰다 — 공기주머니가 아니면 MID 8 이 없다.
  - side 모드의 `*BOUNDARY_SPC_SET` 이 바닥판 세트 3 을 묶는데 side 는 바닥판을 짓지 않아 세트 3 이 없었다.
  이제 전해질은 솔리드 전해질 재질을, side 는 권취처럼 바닥판도 짓는다.
  같은 꼴이 기본 밖에도 있었다(선택 하나씩 바꿔 96 조합을 돌려 찾았다).
  - no_impactor: true(dent · side)는 압입자 · 바닥판을 짓지 않고도 세트 2 · 3 을 SPC · 처방 운동으로 묶었다 — 이제 묶지 않는다.
  - 권취 core_fill: true 의 Wound_Electrolyte 가 solid_electrode 일 때만 적는 섹션 33 을 가리켰다 — 이제 섹션을 적는다.
  - 모르는 mode(`nail` 등)는 적층에서 압입자 없이 세트를 묶었고 권취에서 움직이지 않는 압입자를 지었다 — 이제 rc 1(카탈로그의 enum).

무엇을 보나.
  적층 모드 dent · side · bare · swell × no_pcm true · false 여덟 덱 — 각각 rc 0 · `info --strict` rc 0 · 참조 무결성 OK
  ★side 덱에 바닥판 PART 가 있고 SPC 가 묶는 절점 세트가 다 덱에 있다
  ★적층 · 권취 no_impactor: true(dent · side) · 권취 core_fill: true(dent) — `info --strict` rc 0 · no_impactor 면 SPC_SET 이 없다
  ★mode: nail → rc 1 · 허용값을 말한다 · 덱 없음
  ★적층 탭을 짓지 않는 덱(no_pcm · 단독 swell · bare)은 탭 PART 20 · 21 을 PART 카드에도 파트 세트에도 쓰지 않는다(3차 7판)
  ★쓰는 파트가 없는 재질 카드를 적지 않는다 — 적층 · 권취의 아홉 꼴에서 재질 번호와 파트가 가리키는 번호가 같다(2026-12-28)
  ★쓰는 파트가 없는 섹션 · 모래시계 · 열 재질 카드도 적지 않는다 — 적층 열둘 · 권취 열의 꼴에서 카드의 번호와 파트가 가리키는 번호가 같다(2026-12-28)
  ★지을 수 없는 개수(단위셀 · 감은 바퀴 · 압입자 · 바닥판 · 파우치 모서리)는 rc 1 — 칸과 적은 값을 말하고 덱이 없다(2026-12-28) · 그 칸을 쓰지 않는 덱은 그대로
  ★파트의 요소와 섹션이 같은 종류다(all_shell 의 전극 · 전해질 · 섞은 집전체는 셸 섹션이고 두께가 층 두께다 — 2026-12-28)
  ★권취 나선 판(wound.flat: false) dent · swell — `info --strict` rc 0(3차 6판 — 전해질 채움 PART 의 섹션 33 을 쓴다)

usage: test_battery_deck_refs.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def kw_blocks(path, prefix):
    """prefix 로 시작하는 키워드 블록의 자료 줄(주석 뺀) 목록들 — `_TITLE` 이면 제목 줄을 뺀다."""
    out, cur, skip = [], None, 0
    for l in open(path, encoding="utf-8", errors="replace").read().splitlines():
        if l.startswith("*"):
            k = l.split()[0].upper()
            cur = [] if k.startswith(prefix) else None
            skip = 1 if k.endswith("_TITLE") else 0
            if cur is not None:
                out.append(cur)
            continue
        if cur is not None and not l.startswith("$") and skip:
            skip = 0
            cur.append(l)   # 제목 줄도 남긴다(PART 는 제목이 첫 줄) — 번호 줄은 그 다음
            continue
        if cur is not None and not l.startswith("$"):
            cur.append(l)
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="bstk_")
    try:
        for mode in ("dent", "side", "bare", "swell"):
            for no_pcm in ("true", "false"):
                d = os.path.join(root, "%s_%s" % (mode, no_pcm))
                os.makedirs(d)
                with open(os.path.join(d, "b.yaml"), "w", encoding="utf-8") as f:
                    f.write("output: bt\nmodel_type: stacked\ntier: -1\nmode: %s\nno_pcm: %s\n" % (mode, no_pcm))
                p = subprocess.run([binary, "battery", "b.yaml"], cwd=d, capture_output=True, text=True, timeout=900,
                                   encoding="utf-8", errors="replace")
                ks = [os.path.join(d, f) for f in os.listdir(d) if f.endswith(".k")]
                if not check("%s · no_pcm %s → rc 0 · 덱 하나" % (mode, no_pcm), p.returncode == 0 and len(ks) == 1,
                             (p.returncode, ks, (p.stdout + p.stderr)[-300:])):
                    continue
                q = subprocess.run([binary, "info", ks[0], "--strict"], cwd=d, capture_output=True, text=True,
                                   timeout=900, encoding="utf-8", errors="replace")
                qo = q.stdout + q.stderr
                bad = [l.strip() for l in qo.splitlines() if "정의되지 않" in l or "미정의" in l and "0건" not in l]
                check("★%s · no_pcm %s → info --strict rc 0 · 참조 무결성 OK(예전엔 MID 8 · 세트 3 이 없었다)"
                      % (mode, no_pcm), q.returncode == 0 and "참조 무결성 OK" in qo, (q.returncode, bad[:4]))
                # 탭을 짓지 않는 덱(no_pcm — 단독 swell · bare 는 저절로)은 탭 PART 카드 · 세트 칸도 쓰지 않는다(3차 7판 L-28)
                pids = {int(bl[1][0:10]) for bl in kw_blocks(ks[0], "*PART") if len(bl) > 1 and bl[1][0:10].strip().isdigit()}
                in_sets = set()
                for bl in kw_blocks(ks[0], "*SET_PART_LIST"):
                    for row in bl[2:]:
                        in_sets |= {int(row[i:i + 10]) for i in range(0, len(row.rstrip()), 10) if row[i:i + 10].strip().isdigit()}
                no_tabs = no_pcm == "true" or mode in ("bare", "swell")
                has = {20, 21} & (pids | in_sets)
                check("★%s · no_pcm %s → 탭 PART 20 · 21 이 %s(PART 카드 · 파트 세트 — 예전엔 요소 없이도 썼다)"
                      % (mode, no_pcm, "없다" if no_tabs else "있다"), (not has) if no_tabs else has == {20, 21},
                      (sorted(has), sorted(pids)[:12]))
                if mode != "side":
                    continue
                parts = kw_blocks(ks[0], "*PART")
                ground = [b for b in parts if b and b[0].strip().lower().startswith("ground")]
                spc_sids = {int(b[0][0:10]) for b in kw_blocks(ks[0], "*BOUNDARY_SPC_SET") if b}
                set_ids = {int(b[1][0:10]) for b in kw_blocks(ks[0], "*SET_NODE_LIST_TITLE") if len(b) > 1}
                set_ids |= {int(b[0][0:10]) for b in kw_blocks(ks[0], "*SET_NODE_LIST") if b and b[0][0:10].strip().isdigit()}
                check("★side · no_pcm %s → 바닥판 PART 가 있고 SPC 가 묶는 세트 %s 가 다 덱에 있다" % (no_pcm, sorted(spc_sids)),
                      bool(ground) and spc_sids and spc_sids <= set_ids,
                      ([b[0] for b in parts][:20], sorted(spc_sids), sorted(set_ids)))
        def gen(tag, text):
            d = os.path.join(root, tag)
            os.makedirs(d)
            with open(os.path.join(d, "b.yaml"), "w", encoding="utf-8") as f:
                f.write(text)
            p = subprocess.run([binary, "battery", "b.yaml"], cwd=d, capture_output=True, text=True, timeout=900,
                               encoding="utf-8", errors="replace")
            ks = [os.path.join(d, f) for f in os.listdir(d) if f.endswith(".k")]
            return p.returncode, p.stdout + p.stderr, ks

        def strict(k):
            q = subprocess.run([binary, "info", k, "--strict"], capture_output=True, text=True, timeout=900,
                               encoding="utf-8", errors="replace")
            qo = q.stdout + q.stderr
            return q.returncode == 0 and "참조 무결성 OK" in qo, [l.strip() for l in qo.splitlines() if "정의되지 않" in l][:3]

        for mt in ("stacked", "wound"):
            for mode in ("dent", "side"):
                rc, out, ks = gen("ni_%s_%s" % (mt, mode),
                                  "output: bt\nmodel_type: %s\ntier: -1\nmode: %s\nno_impactor: true\n" % (mt, mode))
                ok, bad = strict(ks[0]) if rc == 0 and len(ks) == 1 else (False, out[-300:])
                spc = kw_blocks(ks[0], "*BOUNDARY_SPC_SET") if len(ks) == 1 else ["?"]
                check("★%s · %s · no_impactor → info --strict rc 0 · SPC_SET 없음(예전엔 없는 세트 2 · 3 을 묶었다)" % (mt, mode),
                      ok and not spc, (rc, bad, len(spc)))
        for mode in ("dent", "swell"):
            rc, out, ks = gen("spiral_%s" % mode, "output: bt\nmodel_type: wound\ntier: -1\nmode: %s\nwound:\n  flat: false\n" % mode)
            ok, bad = strict(ks[0]) if rc == 0 and len(ks) == 1 else (False, out[-300:])
            check("★wound · 나선 판(flat: false) · %s → info --strict rc 0(3차 6판 — 예전엔 전해질 PART 가 없는 섹션 33 을 가리켰다)" % mode,
                  ok, (rc, bad))
        rc, out, ks = gen("cf_wound", "output: bt\nmodel_type: wound\ntier: -1\nmode: dent\ncore_fill: true\n")
        ok, bad = strict(ks[0]) if rc == 0 and len(ks) == 1 else (False, out[-300:])
        check("★wound · dent · core_fill → info --strict rc 0(예전엔 PART 가 없는 섹션 33 을 가리켰다)", ok, (rc, bad))
        # 쓰는 파트가 없는 재질 카드를 적지 않는다(2026-12-28) — 단위셀 하나의 섞은 집전체(MID 9) · 납작한 권취의 전해질(15) · 공기주머니 덱의 전해질(8 · 15)
        geo = "geometry:\n  cell_width: 30\n  cell_height: 30\n  n_unit_cells: %d\n"
        tabs = "tabs:\n  width: 6\n  pos_x_center: 8\n  neg_x_center: 22\n"
        for tag, text, has in (("적층 · 단위셀 하나 · merge_cc", "model_type: stacked\nmerge_cc: true\n" + geo % 1 + tabs, (0, 1)), ("적층 · 단위셀 둘 · merge_cc", "model_type: stacked\nmerge_cc: true\n" + geo % 2 + tabs, (1, 1)),
                               ("적층 · 공기주머니", "model_type: stacked\nairbag_fill: true\n" + geo % 2 + tabs, (0, 0)), ("납작한 권취", "model_type: wound\n" + geo % 1, (0, 0)),
                               ("납작한 권취 · core_fill", "model_type: wound\ncore_fill: true\n" + geo % 1, (0, 1)), ("납작한 권취 · core_fill · 공기주머니", "model_type: wound\ncore_fill: true\nairbag_fill: true\n" + geo % 1, (0, 1)),
                               ("나선 권취", "model_type: wound\n" + geo % 1 + "wound:\n  flat: false\n  n_winds: 3\n", (0, 1)),
                               ("나선 권취 · 틈 0", "model_type: wound\n" + geo % 1 + "wound:\n  flat: false\n  n_winds: 3\nlayer_thickness:\n  electrolyte_buffer: 0\n", (0, 0)),
                               ("나선 권취 · 공기주머니", "model_type: wound\nairbag_fill: true\n" + geo % 1 + "wound:\n  flat: false\n  n_winds: 3\n", (0, 0))):
            rc, out, ks = gen("mat_%d" % len(os.listdir(root)), "output: bt\ntier: -1\nmode: dent\n" + text)
            mats = [int(b[1][:10]) for b in kw_blocks(ks[0], "*MAT_") if len(b) > 1 and b[1][:10].strip().isdigit()] if ks else []
            # 파트 카드는 제목 · 번호 줄의 짝이 한 키워드 아래 이어진다
            used = {int(row[20:30]) for b in (kw_blocks(ks[0], "*PART") if ks else []) for row in b[1::2]}
            check("★%s → 재질마다 쓰는 파트가 있다(섞은 집전체 %d · 전해질 %d)" % ((tag,) + has), rc == 0 and mats and set(mats) == used and (mats.count(9), mats.count(15)) == has and strict(ks[0])[0],
                  (rc, sorted(mats), sorted(used), out[-200:]))
        # 섹션 · 모래시계 · 열 재질도 쓰는 파트가 있는 것만 적는다(2026-12-28) — 예전엔 섞은 집전체의 섹션 12 를 어느 적층 덱에나, 두께 셸 섹션 10 을 solid_electrode 덱에, 모래시계 1 을 두께 셸 · 솔리드 파트가
        # 없는 덱에, 열 재질 여섯을 TMID 가 0 인 권취 · no_thermal 덱에 적었다
        flat, none = "wound:\n  n_winds: 2\n", "layer_thickness:\n  sep_overhang: 0\n  electrolyte_buffer: 0\npouch:\n  buf_x: 0\n  buf_y: 0\n"
        spiral = "wound:\n  flat: false\n  n_winds: 2\n"
        for mt, n, tag, more in [("stacked", n, tag, more) for n, tag, more in ((2, "", ""), (1, "merge_cc", "merge_cc: true\n"), (2, "merge_cc", "merge_cc: true\n"), (2, "merge_cc · solid_electrode", "merge_cc: true\nsolid_electrode: true\n"),
                                (2, "merge_cc · all_shell", "merge_cc: true\nall_shell: true\n"), (2, "solid_electrode", "solid_electrode: true\n"), (2, "all_shell", "all_shell: true\n"), (2, "all_shell · 공기주머니", "all_shell: true\nairbag_fill: true\n"),
                                (2, "all_shell · 둘레의 틈 0", "all_shell: true\n" + none), (2, "phase 2", "phase: 2\n"), (2, "phase 2 · no_thermal", "phase: 2\nno_thermal: true\n"), (2, "phase 2 · merge_cc", "phase: 2\nmerge_cc: true\n"))] + \
                [("wound", 1, tag, more) for tag, more in (("", flat), ("solid_electrode", "solid_electrode: true\n" + flat), ("all_shell", "all_shell: true\n" + flat), ("all_shell · core_fill", "all_shell: true\ncore_fill: true\n" + flat),
                                ("나선 · solid_electrode", "solid_electrode: true\n" + spiral), ("나선 · all_shell · 공기주머니", "all_shell: true\nairbag_fill: true\n" + spiral), ("나선 · core_fill · 공기주머니", "core_fill: true\nairbag_fill: true\n" + spiral),
                                ("phase 2", "phase: 2\n" + flat), ("phase 2 · solid_electrode", "phase: 2\nsolid_electrode: true\n" + flat), ("나선 · phase 2", "phase: 2\n" + spiral))]:
            rc, out, ks = gen("sec_%d" % len(os.listdir(root)), "output: bt\ntier: -1\nmode: dent\nmodel_type: %s\n" % mt + more + geo % n + (tabs if mt == "stacked" else ""))
            rows = [row for b in (kw_blocks(ks[0], "*PART") if ks else []) for row in b[1::2]]
            say = []
            for name, prefix, title, at in (("섹션", "*SECTION_", 0, 10), ("모래시계", "*HOURGLASS", 0, 40), ("열 재질", "*MAT_THERMAL_", 1, 70)):
                cards = {int(b[title][:10]) for b in (kw_blocks(ks[0], prefix) if ks else []) if len(b) > title}
                refs = {int(row[at:at + 10] or 0) for row in rows} - {0}
                if cards != refs:
                    say.append((name, "안 쓰는 %s" % sorted(cards - refs), "없는 %s" % sorted(refs - cards)))
            check("★%s%s → 섹션 · 모래시계 · 열 재질마다 쓰는 파트가 있고 없는 것을 가리키지 않는다" % ("권취" if mt == "wound" else "적층 단위셀 %d" % n, " · " + tag if tag else ""),
                  rc == 0 and rows and not say and strict(ks[0])[0], (rc, say, out[-200:]))
        # all_shell(2026-12-28) — 예전엔 셸로 지은 전극 · 전해질이 두께 셸 · 솔리드 섹션을 가리켜(셸의 두께는 *SECTION_SHELL 이 정한다) OpenRadioss 가 셸마다 두께 0 오류를 냈고, 한 파트에 셸과 솔리드가 섞였다
        def kinds(k):
            """파트 번호 → (요소 종류의 집합, 섹션 종류, 첫 두께)"""
            sec = {}
            for name in ("SHELL", "TSHELL", "SOLID"):
                sec.update({int(b[0][:10]): (name, float(b[1][:10]) if name == "SHELL" else None) for b in kw_blocks(k, "*SECTION_" + name) if b})
            elems = {}
            for name in ("SHELL", "TSHELL", "SOLID"):
                for b in kw_blocks(k, "*ELEMENT_" + name):
                    for row in b:
                        elems.setdefault(int(row[8:16]), set()).add(name)
            return {int(row[:10]): (elems.get(int(row[:10]), set()),) + sec.get(int(row[10:20]), (None, None)) for b in kw_blocks(k, "*PART") for row in b[1::2]}
        thick = "layer_thickness:\n  cathode: 0.06\n  anode: 0.08\n  electrolyte_buffer: 0.25\n"
        for tag, text, want in (("적층", "model_type: stacked\n" + geo % 2 + tabs, {1002: .06, 1004: .08, 1012: .06, 1014: .08, 14: .25}), ("적층 · 섞은 집전체", "model_type: stacked\nmerge_cc: true\n" + geo % 2 + tabs, {1002: .06, 1014: .08, 1006: .02, 14: .25}),
                                ("적층 · solid_electrode", "model_type: stacked\nsolid_electrode: true\n" + geo % 2 + tabs, {1002: .06, 1004: .08, 14: .25}), ("적층 · 공기주머니", "model_type: stacked\nairbag_fill: true\n" + geo % 2 + tabs, {1002: .06, 1004: .08}),
                                ("납작한 권취", "model_type: wound\n" + geo % 1 + "wound:\n  n_winds: 2\n", {2002: .06, 2004: .08}), ("나선 권취", "model_type: wound\n" + geo % 1 + "wound:\n  flat: false\n  n_winds: 2\n", {2002: .06, 2004: .08}),
                                ("납작한 권취 · solid_electrode · core_fill", "model_type: wound\nsolid_electrode: true\ncore_fill: true\n" + geo % 1 + "wound:\n  n_winds: 2\n", {2002: .06, 2004: .08})):
            for shell in (True, False):
                for mode in ("dent", "swell"):
                    rc, out, ks = gen("as_%d" % len(os.listdir(root)), "output: bt\ntier: -1\nmode: %s\n%s" % (mode, "all_shell: true\n" if shell else "") + text + thick)
                    got = kinds(ks[0]) if ks else {}
                    bad = {p: v for p, v in got.items() if v[0] != {v[1]}}
                    thin = {p: got.get(p) for p, w in want.items() if shell and got.get(p, (0, 0, None))[1:] != ("SHELL", w)}
                    check("%s%s · %s%s → 파트의 요소와 섹션이 같은 종류다%s" % ("★" if shell else "", tag, mode, " · all_shell" if shell else "", " · 셸 두께가 층 두께다" if shell else ""),
                          rc == 0 and got and not bad and not thin and strict(ks[0])[0], (rc, bad, thin, out[-200:]))
        # 지을 수 없는 개수(2026-12-28) — 예전엔 요소 없는 파트 · 없는 파트를 가리키는 묶기 · nan 좌표를 rc 0 으로 냈고, 압입자의 음수는 이름 없는 오류로 죽었다
        head = {"stacked": "output: bt\nmodel_type: stacked\ntier: -1\n" + tabs, "wound": "output: bt\nmodel_type: wound\ntier: -1\n"}
        base = {"stacked": {"geometry": "  cell_width: 30\n  cell_height: 30\n  n_unit_cells: 2\n"}, "wound": {"geometry": "  cell_width: 30\n  cell_height: 30\n", "wound": "  n_winds: 2\n"}}
        def counts(mt, mode, sect, key, v, more=""):
            secs = dict(base[mt])
            secs[sect] = re.sub(r"(?m)^  %s: .*\n" % key, "", secs.get(sect, "")) + "  %s: %s\n" % (key, v)
            return gen("cnt_%d" % len(os.listdir(root)), head[mt] + "mode: %s\n%s" % (mode, more) + "".join("%s:\n%s" % x for x in secs.items()))
        for mt, mode, sect, key, vs in (("stacked", "dent", "geometry", "n_unit_cells", (0, -1)), ("stacked", "swell", "geometry", "n_unit_cells", (0,)), ("wound", "dent", "wound", "n_winds", (0, -1)),
                                        ("stacked", "dent", "indenter", "n_circ", (2, 1, 0, -1)), ("wound", "side", "indenter", "n_circ", (2, 0, -1)), ("stacked", "dent", "indenter", "n_radial", (0, -1)),
                                        ("stacked", "side", "indenter", "n_radial", (0, -1)), ("wound", "dent", "indenter", "n_radial", (0, -1)), ("stacked", "dent", "ground_plate", "n_elem", (0, -1)),
                                        ("stacked", "dent", "ground_plate", "n_x", (0,)), ("stacked", "side", "ground_plate", "n_y", (0,)), ("stacked", "dent", "pouch", "n_fillet_segs", (0, -1))):
            for v in vs:
                rc, out, ks = counts(mt, mode, sect, key, v)
                err = [l for l in out.splitlines() if "[ERROR]" in l]
                check("★%s · %s · %s.%s: %d → rc 1 · 칸과 값을 말한다 · 덱 없음" % (mt, mode, sect, key, v), rc == 1 and not ks and len(err) == 1 and key in err[0] and "(적은 값 %d)" % v in err[0], (rc, len(ks), err[:2], out[-200:]))
        for mt, mode, sect, key, v, more in (("stacked", "dent", "geometry", "n_unit_cells", 1, ""), ("wound", "dent", "wound", "n_winds", 1, ""), ("stacked", "dent", "indenter", "n_circ", 3, ""), ("stacked", "dent", "indenter", "n_radial", 1, ""),
                                             ("stacked", "dent", "ground_plate", "n_elem", 1, ""), ("stacked", "dent", "pouch", "n_fillet_segs", 1, ""), ("wound", "dent", "ground_plate", "n_elem", 0, ""), ("wound", "dent", "pouch", "n_fillet_segs", 0, ""),
                                             ("stacked", "swell", "indenter", "n_circ", 0, ""), ("stacked", "dent", "geometry", "n_unit_cells", 0, "target_thickness: 0.5\n"), ("wound", "dent", "geometry", "n_unit_cells", 0, "")):
            rc, out, ks = counts(mt, mode, sect, key, v, more)
            check("%s · %s · %s.%s: %d%s → 그대로 짓는다" % (mt, mode, sect, key, v, " · " + more.strip() if more else ""), rc == 0 and len(ks) == 1 and strict(ks[0])[0], (rc, out[-300:]))
        for mt in ("stacked", "wound"):
            rc, out, ks = gen("nail_%s" % mt, "output: bt\nmodel_type: %s\ntier: -1\nmode: nail\n" % mt)
            check("★%s · mode: nail → rc 1 · 허용값과 indenter type 을 말한다 · 덱 없음(예전엔 rc 0)" % mt,
                  rc == 1 and "모르는 mode" in out and "swell" in out and "type: nail" in out and not ks, (rc, out[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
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
