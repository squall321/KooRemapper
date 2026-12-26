# help 면이 찍는 내용이 실제 동작과 같은지 보는 회귀 시험 — 찍힌 예제 블록을 그대로 실행해 본다
"""
사용: python3 tools/regress/test_help_truth.py <KooRemapper 바이너리>

배경
  - 'help assemble' 의 restack/bend/indent 블록이 바이너리가 거절하는 키를 찍었다
    (restack 'source_pid' → missing target_pid, bend 'deflection_file' → invalid source '',
     indent 'direction: z' → invalid direction 'z'). 찍힌 블록은 그대로 돌아가야 한다.
  - 'help generate-var' 예제가 --no-scale 을 달아 100x1x1 퇴화 메시를 냈다.
  - 'help load' 가 압력을 내는 mode: gravity 와 없는 select: all 을 문서화했다.
  - '--help 공통 규칙' 의 '경로는 작업 폴더 기준' 이 거짓이었다(YAML 이 있는 폴더 기준).
  - 한때 '예외: load/boundary/contact/relax/… 는 폴더 없는 이름만 YAML 폴더 기준' 이라고 적었는데,
    그 갈래가 모두 YAML 폴더 기준으로 고쳐진 뒤에도 문장이 남아 다시 거짓이 됐다.
    matdb 의 database 도 같은 규칙으로 고쳐졌는데 '아직 작업 폴더 기준' 이라는 예외 문장이
    또 남았다 — 없앤 예외를 계속 적지 않는지 아래에서 못 박는다. 지금 남은 예외는 map 뿐이다.
  - 'generate-var --no-scale' 을 'use YAML lengths as-is' 라고 적었지만 J/K 는 1.0 이 된다.
  - 'prestress --strain' / 'strain --type' 이 모르는 값을 조용히 기본값으로 삼켰다.
  - 'prestress --strain log' 는 green 과 바이트 동일한 결과였다(help 에만 있던 값).
  - restack·merge 가 비운 PID·지운 요소·지운 노드를 가리키던 자리를 옮기기 시작했다 —
    help 가 rc=1 과 pid_refs 를 적지 않으면 자동화는 경고를 못 보고 그 덱을 솔버로 넘긴다.
    스칼라 PID 칸의 동작이 restack(manual)과 merge(옮김)로 갈리는 것도 여기서 못 박는다.
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS = []
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))

BOX = ("output: box.k\nlx: 20.0\nly: 10.0\nlz: 2.0\nnx: 10\nny: 5\nnz: 2\n"
       "rho: 7.85e-9\nE: 210000.0\nnu: 0.3\nmid: 1\nsecid: 1\npid: 1\npart_title: PLATE\n")


def check(name, cond, detail=""):
    print("  %-66s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append(f"{name} {detail}")


def run(binary, cwd, *args):
    p = subprocess.run([binary, *args], cwd=cwd, capture_output=True, text=True, timeout=600)
    return p.returncode, p.stdout + p.stderr


def help_text(binary, *args):
    return run(binary, REPO, "help", *args)[1]


def op_block(text, opname):
    """'help assemble' 의 'Operation Types' 에서 한 op 블록(하위 들여쓰기 줄)을 떼어낸다."""
    lines = text.splitlines()
    body, started = [], False
    for ln in lines:
        if not started:
            if ln.startswith("  " + opname + " ") and not ln.startswith("   "):
                started = True
            continue
        if ln.strip() == "":
            break
        if not ln.startswith("    "):
            break
        body.append(ln)
    return body


def bbox(path):
    """k 파일 *NODE 의 경계 상자 크기 [dx, dy, dz] — 고정폭 8/16/16/16."""
    xs, ys, zs, sect = [], [], [], ""
    for ln in open(path, errors="replace"):
        if ln.startswith("*"):
            sect = ln.strip().upper()
            continue
        if sect != "*NODE" or not ln.strip() or ln.startswith("$"):
            continue
        try:
            xs.append(float(ln[8:24])); ys.append(float(ln[24:40])); zs.append(float(ln[40:56]))
        except ValueError:
            pass
    return [max(v) - min(v) for v in (xs, ys, zs)] if xs else None


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    tmp = tempfile.mkdtemp(prefix="help_truth_")
    open(os.path.join(tmp, "box.yaml"), "w").write(BOX)
    rc, out = run(binary, tmp, "generate", "box", "box.yaml")
    if rc != 0:
        print("생성 실패 — 시험 중단:", out[-300:])
        return 2

    print("[help assemble 의 op 블록을 그대로 assemble 로 실행]")
    asm = help_text(binary, "assemble")
    for opname in ("restack", "bend", "indent"):
        body = op_block(asm, opname)
        if not body:
            check(f"assemble: help 에 {opname} 블록이 있음", False, "블록 없음")
            continue
        yml = os.path.join(tmp, f"help_{opname}.yaml")
        with open(yml, "w") as f:
            f.write("base_model: box.k\noutput: help_%s_out\nmaterial:\n  E: 210000.0\n  nu: 0.3\n"
                    "operations:\n  - type: %s\n" % (opname, opname))
            f.write("\n".join(body) + "\n")
        rc, out = run(binary, tmp, "assemble", f"help_{opname}.yaml")
        made = os.path.exists(os.path.join(tmp, f"help_{opname}_out.k"))
        check(f"assemble: help 의 {opname} 블록이 그대로 돌아감 (rc=0)",
              rc == 0 and made and "[ERROR]" not in out, f"rc={rc} {out[-300:]}")

    print("[help generate-var 예제 — 퇴화 메시가 아니어야 한다]")
    gv = help_text(binary, "generate-var")
    check("generate-var: 예제 명령에 --no-scale 이 없음",
          "--no-scale var.yaml" not in gv, gv[gv.find("$ KooRemapper generate-var"):][:120])
    cmd = [l[2:] for l in gv.splitlines() if l.startswith("$ KooRemapper generate-var")]
    if not cmd:
        check("generate-var: 예제 명령을 help 에서 찾음", False)
    else:
        var = os.path.join(tmp, "var.yaml")
        files, cur, in_ex = {}, None, False
        for ln in gv.splitlines():
            if ln.startswith("-----8<----- 여기부터"):
                in_ex = True
                continue
            if ln.startswith("-----8<----- 여기까지"):
                in_ex = False
                continue
            if not in_ex:
                continue
            if ln.startswith("--- 파일: ") and ln.endswith(" ---"):
                cur = ln[len("--- 파일: "):-4]
                files[cur] = ""
                continue
            if ln.startswith("$ "):
                cur = None
                continue
            if cur is not None:
                files[cur] += ln + "\n"
        for n, c in files.items():
            open(os.path.join(tmp, n), "w").write(c)
        rc, out = run(binary, tmp, *cmd[0].split()[1:])
        got = bbox(os.path.join(tmp, "var.k")) if os.path.exists(os.path.join(tmp, "var.k")) else None
        want = [100.0, 10.0, 2.0]
        check("generate-var: 예제 결과가 reference dimensions 100x10x2 (100x1x1 퇴화 아님)",
              rc == 0 and got is not None and all(abs(g - w) < 1e-3 for g, w in zip(got, want)),
              f"rc={rc} bbox={got}")
        # --no-scale 은 '기준 메시 파일(--ref / reference.flat_mesh)을 무시' 하는 것이고,
        # YAML 에 적은 reference.dimensions 는 그대로 적용된다(치수를 1.0 으로 뭉개던 결함을 고쳤다).
        check("generate-var: --no-scale 을 'use YAML lengths as-is' 라고 하지 않음",
              "use YAML lengths as-is" not in gv,
              [l for l in gv.splitlines() if "no-scale" in l])
        check("generate-var: --no-scale 설명이 dimensions 는 계속 적용됨을 밝힘",
              "dimensions" in gv and "still apply" in gv,
              [l for l in gv.splitlines() if "no-scale" in l or "dimensions" in l])
        rc, out = run(binary, tmp, "generate-var", "--no-scale", "var.yaml", "var_ns.k")
        ns = bbox(os.path.join(tmp, "var_ns.k")) if os.path.exists(os.path.join(tmp, "var_ns.k")) else None
        check("generate-var: --no-scale 에서도 reference.dimensions 100x10x2 가 지켜짐",
              rc == 0 and ns is not None and all(abs(g - w) < 1e-3 for g, w in zip(ns, want)),
              f"rc={rc} bbox={ns}")
        _ = var

    print("[help load — 지원하지 않는 값을 문서에 남기지 않는다]")
    ld = help_text(binary, "load")
    check("load: gravity 모드를 문서에 쓰지 않음", "gravity" not in ld and "중력" not in ld,
          [l for l in ld.splitlines() if "gravity" in l or "중력" in l])
    check("load: select 에 없는 'all' 을 쓰지 않음",
          "| all" not in ld and "tied | all" not in ld and
          not any(l.strip().startswith("all ") for l in ld.splitlines()),
          [l for l in ld.splitlines() if l.strip().startswith("all ")])
    for v in ("normal_pressure", "force", "tied", "set"):
        check(f"load: 실제 지원값 '{v}' 가 문서에 있음", v in ld)

    print("[--help 공통 규칙 — 실제 동작과 같은가]")
    rc, top = run(binary, REPO, "--help")
    rules = top[top.find("공통 규칙"):]
    check("공통 규칙: '경로는 작업 폴더 기준' 이라고 더는 말하지 않음",
          "경로는 작업 폴더 기준" not in rules, rules[:400])
    check("공통 규칙: YAML 안 경로는 YAML 파일 폴더 기준이라고 적음",
          "YAML 파일이 있는 폴더" in rules, rules[:400])
    check("공통 규칙: 단독 명령의 다중 operations 거부를 적음",
          "operations" in rules and "2개 이상" in rules, rules[:400])
    check("공통 규칙: 주석·따옴표 제거 규칙을 적음",
          "주석" in rules and "따옴표" in rules, rules[:400])

    # 규칙 (a) 를 실제로 확인 — cfg/strip.yaml 의 ../data/... 가 cfg 기준으로 풀린다
    os.makedirs(os.path.join(tmp, "cfg"), exist_ok=True)
    os.makedirs(os.path.join(tmp, "data"), exist_ok=True)
    open(os.path.join(tmp, "data", "box.yaml"), "w").write(BOX)
    run(binary, os.path.join(tmp, "data"), "generate", "box", "box.yaml")
    open(os.path.join(tmp, "cfg", "strip.yaml"), "w").write(
        "model: ../data/box.k\noutput: ../data/box_stripped.k\nkeywords:\n  - CONTACT\n")
    rc, out = run(binary, tmp, "strip", "cfg/strip.yaml")
    check("규칙(a): strip cfg/strip.yaml 의 출력이 작업 폴더가 아니라 cfg/../data 로 감",
          os.path.exists(os.path.join(tmp, "data", "box_stripped.k")) and
          not os.path.exists(os.path.join(tmp, "box_stripped.k")), f"rc={rc} {out[-200:]}")

    # 규칙(a) 는 load/boundary/contact/relax/database/implicit/modal/ale/cclip/matdb 에도 똑같이 적용된다 —
    # 폴더가 붙은 상대 경로까지 YAML 폴더 기준이다. help 가 그렇게 적고 있는지, 실제로 그렇게 도는지 본다.
    check("공통 규칙: 폴더 붙은 상대 경로도 YAML 폴더 기준이라고 적음",
          "폴더가 붙은 상대 경로" in rules and "load/boundary" not in rules, rules[:700])
    check("공통 규칙: matdb 의 database 도 YAML 폴더 기준이라고 적음",
          "matdb" in rules and "database" in rules
          and "database 키는 아직 작업 폴더 기준" not in rules, rules[:900])
    check("공통 규칙: 남은 작업 폴더 기준 예외로 map 만 적음",
          "남은 예외" in rules and "map" in rules, rules[:900])
    # 없앤 예외를 다시 사실처럼 적지 않는지 — '예외' 로 시작하는 줄에 matdb/database 가 없어야 한다
    exc_lines = [ln for ln in rules.splitlines() if "예외" in ln]
    check("공통 규칙: '예외' 줄에 matdb·database 가 남아 있지 않다",
          not any(("matdb" in ln or "database" in ln) for ln in exc_lines), exc_lines)
    open(os.path.join(tmp, "cfg", "box.k"), "wb").write(
        open(os.path.join(tmp, "data", "box.k"), "rb").read())
    LOAD_CASE = "loads:\n  - part: 1\n    mode: normal_pressure\n    value: 1.0\n"
    BND_CASE = ("boundaries:\n  - part: 1\n    dof: all\n    direction: [0, 0, -1]\n"
                "    select: direction\n    angle: 45.0\n")
    for cmd, case in (("load", LOAD_CASE), ("boundary", BND_CASE)):
        open(os.path.join(tmp, "cfg", f"{cmd}_name.yaml"), "w").write(
            f"model: box.k\noutput: {cmd}_name_out.k\n" + case)
        rc, out = run(binary, tmp, cmd, f"cfg/{cmd}_name.yaml")
        check(f"규칙(a): {cmd} 의 폴더 없는 이름은 YAML 폴더(cfg) 기준으로 풀린다",
              f"[{cmd}] Model: cfg/box.k" in out, f"rc={rc} {out[-200:]}")
        open(os.path.join(tmp, "cfg", f"{cmd}_rel.yaml"), "w").write(
            f"model: ../data/box.k\noutput: ../data/{cmd}_rel_out.k\n" + case)
        rc, out = run(binary, tmp, cmd, f"cfg/{cmd}_rel.yaml")
        # 폴더가 붙은 상대 경로도 YAML 폴더 기준이다 — cfg/../data 로 풀려 실제로 산출물이 거기 생긴다.
        check(f"규칙(a): {cmd} 의 '../data/box.k' 도 YAML 폴더(cfg) 기준으로 풀린다",
              rc == 0 and f"[{cmd}] Model: cfg/../data/box.k" in out and
              os.path.exists(os.path.join(tmp, "data", f"{cmd}_rel_out.k")) and
              not os.path.exists(os.path.join(tmp, f"{cmd}_rel_out.k")),
              f"rc={rc} {out[-200:]}")

    # 규칙 (b)
    open(os.path.join(tmp, "multi.yaml"), "w").write(
        "base_model: box.k\noutput: multi_out\noperations:\n  - type: hex20\n  - type: tet10\n")
    rc, out = run(binary, tmp, "convert", "multi.yaml")
    check("규칙(b): 단독 convert 가 operations 2개 YAML 을 rc=1 로 거절하고 assemble 안내",
          rc == 1 and "assemble multi.yaml" in out, f"rc={rc} {out[-300:]}")

    # 규칙 (c)
    open(os.path.join(tmp, "cmt.yaml"), "w").write(
        'output: "cmt#1.k"   # 주석\nlx: 20.0\nly: 10.0\nlz: 2.0\nnx: 2\nny: 2\nnz: 1\n'
        "rho: 7.85e-9\nE: 210000.0\nnu: 0.3\nmid: 1\nsecid: 1\npid: 1\n")
    rc, out = run(binary, tmp, "generate", "box", "cmt.yaml")
    check("규칙(c): 값 뒤 주석은 떼고 따옴표는 벗기되 따옴표 안 '#' 는 값으로 남음",
          rc == 0 and os.path.exists(os.path.join(tmp, "cmt#1.k")),
          f"rc={rc} {sorted(os.listdir(tmp))[:12]}")

    print("[prestress --strain / strain --type — 모르는 값을 삼키지 않는다]")
    run(binary, tmp, "generate", "--dim-i", "10", "--dim-j", "5", "arc", "demo")
    # prestress 의 log 는 green 과 바이트 동일한 결과를 냈다(요약도 'Green-Lagrange') —
    # 구현될 때까지 help·허용목록에서 빼, 매뉴얼·플랫폼 카탈로그와 같은 값 집합(engineering/green)이 된다.
    for cmd, flag, allowed in (("prestress", "--strain", ("engineering", "green")),
                               ("strain", "--type", ("engineering", "green", "log"))):
        ext = ".dynain" if cmd == "prestress" else ".csv"
        listing = ", ".join(allowed)
        hlp = help_text(binary, cmd)
        check(f"{cmd} {flag}: help 가 적은 값 집합이 허용목록과 같음 ({listing})",
              all(v in hlp for v in allowed) and
              ("log" in allowed or "green (default), log" not in hlp),
              [l for l in hlp.splitlines() if flag in l])
        for v in allowed:
            rc, out = run(binary, tmp, cmd, flag, v, "demo_flat.k", "demo_bent.k", f"{cmd}_{v}{ext}")
            check(f"{cmd} {flag} {v}: 허용값은 그대로 동작 (rc=0)", rc == 0, f"rc={rc} {out[-200:]}")
        for v in ("bogus",) + tuple(x for x in ("log",) if x not in allowed):
            rc, out = run(binary, tmp, cmd, flag, v, "demo_flat.k", "demo_bent.k", f"{cmd}_bogus{ext}")
            check(f"{cmd} {flag} {v}: rc=1 + 허용값 목록",
                  rc == 1 and listing in out, f"rc={rc} {out[-300:]}")
        check(f"{cmd} {flag} bogus: 결과 파일을 쓰지 않음",
              not os.path.exists(os.path.join(tmp, f"{cmd}_bogus{ext}")))

    # 규칙 (d) 탭 / (e) BOM — 공통 규칙 블록에 적혀 있고 실제로 그렇게 도는가
    check("공통 규칙: YAML 들여쓰기 탭 거절을 적음",
          "탭" in rules and "종료 코드 1" in rules, rules[:900])
    check("공통 규칙: UTF-8 BOM 무시를 적음", "BOM" in rules, rules[:900])
    open(os.path.join(tmp, "tab.yaml"), "w").write(
        'model: box.k\noutput: tab_out.k\nkeywords:\n\t- "*NODE"\n')
    rc, out = run(binary, tmp, "strip", "tab.yaml")
    check("규칙(d): 탭 들여쓰기 YAML 이 rc=1 + [ERROR] 이고 출력 파일이 없음",
          rc == 1 and "[ERROR]" in out and not os.path.exists(os.path.join(tmp, "tab_out.k")),
          f"rc={rc} {out[-200:]}")
    open(os.path.join(tmp, "bom.yaml"), "wb").write(
        b"\xef\xbb\xbf" + b'model: box.k\noutput: bom_out.k\nkeywords:\n  - "*NODE"\n')
    rc, out = run(binary, tmp, "strip", "bom.yaml")
    check("규칙(e): BOM 이 붙은 YAML 도 그대로 돌아감",
          rc == 0 and os.path.exists(os.path.join(tmp, "bom_out.k")), f"rc={rc} {out[-200:]}")
    # 두 규칙 모두 예외가 남아 있다(매뉴얼 §3.1 (d)(e)) — 문구와 실제 동작을 함께 잠근다.
    # 무조건문으로 적으면 윈도우 사용자가 --help 가 괜찮다고 한 입력으로 rc=1 을 맞는다.
    check("공통 규칙: 탭 검사의 예외(되감을 수 없는 입력)를 적음",
          "예외: 되감을 수 없는 입력" in rules, rules[:1200])
    check("공통 규칙: BOM 은 예외 없이 무시한다고 적음(map·squeeze 도 고쳐졌다)",
          "BOM 에서 실패" not in rules, rules[:1200])
    open(os.path.join(tmp, "map_tab.yaml"), "w").write(
        "bent: bent.k\nflat: flat.k\noutput: map_tab_out.k\nnotes:\n\t- memo\n")
    rc, out = run(binary, tmp, "map", "map_tab.yaml")
    check("규칙(d): map 도 탭 들여쓰기를 rc=1 로 거절한다",
          rc == 1 and "탭을 쓸 수 없습니다" in out, f"rc={rc} {out[-200:]}")
    open(os.path.join(tmp, "sq_bom.yaml"), "wb").write(
        b"\xef\xbb\xbf" + b"parts:\n  - pid: 1\n    eps_x: -0.01\n"
        b"material:\n  E: 210000.0\n  nu: 0.3\n")
    rc, out = run(binary, tmp, "squeeze", "box.k", "sq_bom.yaml", "sq_bom")
    check("규칙(e): squeeze 도 BOM 붙은 config 를 그대로 읽는다",
          rc == 0 and os.path.exists(os.path.join(tmp, "sq_bom.k")), f"rc={rc} {out[-200:]}")

    print("[열거값 표기 — help 가 적은 허용값이 바이너리와 같은가]")
    # boundary 와 load 의 select 는 값 집합이 다르다(boundary: all, load: tied). 한쪽 목록을 베껴 적으면
    # 사용자가 rc=1 을 맞는다.
    bnd = help_text(binary, "boundary")
    check("boundary: select 의 set (기존 *SET_NODE, set_id 필요)을 적음",
          "set(기존 *SET_NODE, set_id 필요)" in bnd,
          [l for l in bnd.splitlines() if "select" in l])
    check("boundary: load 와 select 값 집합이 다름을 적음",
          "load 의 select(direction|set|tied)와 값이 다르다" in bnd,
          [l for l in bnd.splitlines() if "select" in l])
    open(os.path.join(tmp, "bnd_tied.yaml"), "w").write(
        "model: box.k\noutput: bnd_tied.k\nboundaries:\n  - part: 1\n    dof: xyz\n    select: tied\n")
    rc, out = run(binary, tmp, "boundary", "bnd_tied.yaml")
    check("boundary: select 'tied' 는 rc=1 + 허용목록 (direction, all, set)",
          rc == 1 and "allowed: direction, all, set" in out, f"rc={rc} {out[-200:]}")
    open(os.path.join(tmp, "bnd_all.yaml"), "w").write(
        "model: box.k\noutput: bnd_all.k\nboundaries:\n  - part: 1\n    dof: xyz\n    select: all\n")
    rc, out = run(binary, tmp, "boundary", "bnd_all.yaml")
    check("boundary: select 'all' 은 실제로 동작 (rc=0)",
          rc == 0 and os.path.exists(os.path.join(tmp, "bnd_all.k")), f"rc={rc} {out[-200:]}")

    rst = help_text(binary, "restack")
    check("restack: element_type 허용값(solid|tshell|shell)을 적음",
          all(v in rst for v in ("solid", "tshell", "shell")),
          [l for l in rst.splitlines() if "element_type" in l])
    check("restack: direction 허용값(auto|x|y|z, +/- 부호)을 적음",
          "auto" in rst and "direction" in rst,
          [l for l in rst.splitlines() if "direction" in l])
    RESTACK_LAYERS = ("    layers:\n      - thickness: 0.5\n        material_card: |\n"
                      "          *MAT_ELASTIC\n          $#     mid        ro         e        pr\n"
                      "              MID001  7.85E-09  2.10E+05       0.3\n")
    open(os.path.join(tmp, "rs_bad.yaml"), "w").write(
        "base_model: box.k\noutput: rs_bad\noperations:\n  - type: restack\n    target_pid: 1\n"
        "    direction: z\n    element_type: hex\n" + RESTACK_LAYERS)
    rc, out = run(binary, tmp, "restack", "rs_bad.yaml")
    check("restack: element_type 'hex' 는 rc=1 + 허용목록 (solid, tshell, shell)",
          rc == 1 and "allowed: solid, tshell, shell" in out, f"rc={rc} {out[-250:]}")
    open(os.path.join(tmp, "rs_dir.yaml"), "w").write(
        "base_model: box.k\noutput: rs_dir\noperations:\n  - type: restack\n    target_pid: 1\n"
        "    direction: w\n" + RESTACK_LAYERS)
    rc, out = run(binary, tmp, "restack", "rs_dir.yaml")
    check("restack: direction 'w' 는 rc=1 + 허용목록 (auto, x, y, z, +x ...)",
          rc == 1 and "auto, x, y, z" in out, f"rc={rc} {out[-250:]}")

    stb = help_text(binary, "stabilize")
    check("stabilize: level 범위 0~12 를 적음", "0~12" in stb,
          [l for l in stb.splitlines() if "level" in l])
    open(os.path.join(tmp, "stab13.yaml"), "w").write(
        "model: box.k\noutput: stab13.k\nstabilize: explicit\nlevel: 13\n")
    rc, out = run(binary, tmp, "stabilize", "stab13.yaml")
    check("stabilize: level 13 은 rc=1 + 0~12 안내",
          rc == 1 and "0~12" in out, f"rc={rc} {out[-200:]}")

    mdb = help_text(binary, "matdb")
    check("matdb: damping_preset 허용값을 적음",
          "damping_preset" in mdb and "quasi_static" in mdb,
          [l for l in mdb.splitlines() if "damping_preset" in l])
    open(os.path.join(tmp, "md_bad.yaml"), "w").write(
        "model: box.k\noutput: md_bad.k\nmat_type: MAT_ELASTIC\ndamping_preset: bogus\n"
        'materials:\n  - mid: 1\n    match: "*"\n')
    rc, out = run(binary, tmp, "matdb", "md_bad.yaml")
    check("matdb: damping_preset 'bogus' 는 rc=1 + 허용목록",
          rc == 1 and "smartphone_drop" in out and "quasi_static" in out, f"rc={rc} {out[-250:]}")

    # contact 의 create type 만은 D1(rc=1)이 아니라 '경고 후 그대로 기록' 이다 — help 가 그렇게 적는가
    ctc = help_text(binary, "contact")
    check("contact: create 의 type 은 경고 후 그대로 쓴다고 적음",
          "경고" in ctc and "type" in ctc, [l for l in ctc.splitlines() if "type" in l])
    open(os.path.join(tmp, "ct_odd.yaml"), "w").write(
        "model: box.k\noutput: ct_odd.k\ncontacts:\n  - action: create\n"
        "    type: automatic_nodes_to_surface_bogus\n    slave: { pid: 1 }\n    master: { pid: 1 }\n")
    # ⚠ master 를 준다 — 단일면이 아닌 형에 master 가 없으면 10-24 부터 rc=1 이다(예전엔 MSID 0 인 접촉을 썼다).
    rc, out = run(binary, tmp, "contact", "ct_odd.yaml")
    check("contact: 모르는 create type 은 rc=0 + 경고 + 그대로 기록",
          rc == 0 and os.path.exists(os.path.join(tmp, "ct_odd.k")) and
          "not a known contact keyword" in out and "[ERROR]" not in out,
          f"rc={rc} {out[-250:]}")

    print("[matdb 사례 — 컨테이너 밖에서도 그대로 돈다]")
    check("matdb: 사례가 SIF 절대경로(/opt/kooremapper/...)를 박아 두지 않음",
          "/opt/kooremapper/materials" not in mdb.split("-----8<----- 여기까지")[0],
          [l for l in mdb.splitlines() if "/opt/kooremapper" in l])
    # database 를 생략한 YAML 이 번들 DB 를 스스로 찾는가 — 작업 폴더에 materials/ 가 없는 자리에서
    os.makedirs(os.path.join(tmp, "nomat"), exist_ok=True)
    open(os.path.join(tmp, "nomat", "box.k"), "wb").write(
        open(os.path.join(tmp, "box.k"), "rb").read())
    open(os.path.join(tmp, "nomat", "md.yaml"), "w").write(
        "model: box.k\noutput: md_bundle.k\nmat_type: MAT_ELASTIC\n"
        'materials:\n  - mid: 1\n    match: "*"\n')
    # 번들 DB 는 작업 폴더 materials/ → 바이너리 옆 materials/·../materials/ 순으로 찾는다.
    # 갓 빌드한 트리에는 build/dev/materials 가 없다(dist/materials 를 복사해야 생긴다) — 그때는 건너뛴다.
    bindir = os.path.dirname(os.path.realpath(binary))
    bundle = [os.path.join(bindir, "materials", "material_db.json"),
              os.path.join(bindir, "..", "materials", "material_db.json")]
    if not any(os.path.isfile(b) for b in bundle):
        print("  SKIP: 바이너리 옆 materials/material_db.json 없음 "
              "(cp -r dist/materials <빌드 트리>/ 후 다시 돌릴 것)")
    else:
        rc, out = run(binary, tmp, "matdb", "nomat/md.yaml")
        check("matdb: database 를 생략하면 번들 DB 를 스스로 찾는다 (rc=0)",
              rc == 0 and os.path.exists(os.path.join(tmp, "nomat", "md_bundle.k")),
              f"rc={rc} {out[-250:]}")

    print("[restack·merge 의 죽은 PID 참조 — help 문구가 실제 동작과 같은가]")
    # help 가 '옮긴다' 고만 적고 rc=1 을 안 적으면, 자동화는 경고를 못 보고 빈 파트를 가리키는
    # 덱을 그대로 솔버에 넘긴다. 문구와 종료 코드를 함께 잠근다.
    rst = help_text(binary, "restack")
    mrg = help_text(binary, "merge")
    for nm, txt in (("restack", rst), ("merge", mrg)):
        check(f"{nm}: 원 파트가 요소 0 개인 빈 파트로 남는다고 적음",
              "요소 0 개인 빈 파트" in txt, [l for l in txt.splitlines() if "빈 파트" in l])
        check(f"{nm}: pid_refs 허용값(strict 기본, warn)을 적음",
              "pid_refs: strict(기본) | warn" in txt,
              [l for l in txt.splitlines() if "pid_refs" in l])
        check(f"{nm}: 못 옮기면 rc=1 이고 덱은 쓴다고 적음",
              "못 옮긴 자리가 하나라도 남으면 rc=1 이고 덱은 쓴다" in txt,
              [l for l in txt.splitlines() if "rc=1" in l])
        check(f"{nm}: 덱 머리의 $ KOOREMAPPER-PIDREF 블록을 적음",
              "$ KOOREMAPPER-PIDREF" in txt and "*KEYWORD 바로 뒤" in txt,
              [l for l in txt.splitlines() if "PIDREF" in l])
    # 스칼라 PID 칸은 restack(층 N 개)과 merge(새 PID 1 개)의 동작이 갈린다 — 한쪽 문장을 베껴 적으면
    # 사용자가 restack 결과를 '옮겨졌겠지' 하고 넘긴다.
    check("restack: 스칼라 PID 칸은 manual 로 남는다고 적음",
          "manual(직접 고치세요)로 남는다" in rst and "merge 는 이 칸들을 옮긴다" in rst,
          [l for l in rst.splitlines() if "manual" in l])
    # *ELEMENT_MASS 는 스칼라 PID 칸 목록에 넣으면 안 된다 — merge 도 manual 로 남긴다(아래에서 실행으로 확인).
    # operations[].pid_refs 는 assemble 에서 쓰는 키인데 'help assemble' 이 한 번도 적지 않았다.
    asm_help = help_text(binary, "assemble")
    check("help assemble: operations[] 의 pid_refs 를 적음",
          "pid_refs: strict(기본) | warn" in asm_help,
          [l for l in asm_help.splitlines() if "pid_refs" in l])

    check("restack·merge: *ELEMENT_MASS 를 '옮기는 스칼라 PID 칸' 목록에 넣지 않음",
          "*INITIAL_VELOCITY_GENERATION, *ELEMENT_MASS)" not in rst and
          "*INITIAL_VELOCITY_GENERATION, *ELEMENT_MASS)" not in mrg,
          [l for l in (rst + mrg).splitlines() if "ELEMENT_MASS" in l])
    check("merge: 스칼라 PID 칸까지 새 PID 로 바꾼다고 적음",
          "도 새 PID 로 바꾼다" in mrg and "restack 은 이 칸들을 manual 로 남긴다" in mrg,
          [l for l in mrg.splitlines() if "새 PID 로 바꾼다" in l])

    RS_OPS = ("operations:\n  - type: restack\n    target_pid: 1\n    direction: z\n" + RESTACK_LAYERS)
    # box.k 에 층 PID 로 나눌 수 없는 스칼라 PID 칸(*DATABASE_HISTORY_PART)과 펼 수 있는 세트를 함께 둔다
    dead = open(os.path.join(tmp, "box.k")).read().replace(
        "*END", "*DATABASE_HISTORY_PART\n$#     pid\n         1\n"
                "*SET_PART_LIST\n$#     sid\n         9\n         1\n*END")
    open(os.path.join(tmp, "box_dead.k"), "w").write(dead)
    open(os.path.join(tmp, "rs_dead.yaml"), "w").write(
        "base_model: box_dead.k\noutput: rs_dead\n" + RS_OPS)
    rc, out = run(binary, tmp, "restack", "rs_dead.yaml")
    head = open(os.path.join(tmp, "rs_dead.k")).read().splitlines()[:12]
    check("restack: 옮기지 못한 스칼라 PID 칸이 남으면 rc=1 (덱은 쓴다)",
          rc == 1 and os.path.exists(os.path.join(tmp, "rs_dead.k")) and
          "*DATABASE_HISTORY_PART (manual)" in out, f"rc={rc} {out[-300:]}")
    check("restack: 덱 머리 *KEYWORD 바로 뒤에 $ KOOREMAPPER-PIDREF 블록이 있다",
          head[0].startswith("*KEYWORD") and head[1].startswith("$ KOOREMAPPER-PIDREF") and
          any(l.startswith("$ KOOREMAPPER-PIDREF-END") for l in head), head[:4])
    check("restack: 펼 수 있는 *SET_PART_LIST 는 층 PID 전부로 옮겨진다(moved)",
          "*SET_PART_LIST (moved)" in out, [l for l in out.splitlines() if "SET_PART_LIST" in l])
    open(os.path.join(tmp, "rs_warn.yaml"), "w").write(
        "base_model: box_dead.k\noutput: rs_warn\npid_refs: warn\n" + RS_OPS)
    rc, out = run(binary, tmp, "restack", "rs_warn.yaml")
    check("restack: pid_refs 'warn' 은 같은 보고에 rc=0",
          rc == 0 and "*DATABASE_HISTORY_PART (manual)" in out, f"rc={rc} {out[-300:]}")
    open(os.path.join(tmp, "rs_pr_bad.yaml"), "w").write(
        "base_model: box_dead.k\noutput: rs_pr_bad\npid_refs: bogus\n" + RS_OPS)
    rc, out = run(binary, tmp, "restack", "rs_pr_bad.yaml")
    check("restack: pid_refs 'bogus' 는 rc=1 + must be one of strict, warn",
          rc == 1 and "invalid pid_refs 'bogus' (must be one of strict, warn)" in out,
          f"rc={rc} {out[-300:]}")

    # 비-tied 접촉은 shell 층이 섞이면 옮기지 않는다 — help 가 조건 없이 'STYP 3→2 로 바꾼다' 라고만
    # 적으면 shell restack 이 rc=1 로 멈추는 이유를 사용자가 못 찾는다.
    check("restack: 비-tied 접촉은 shell 층이 섞이면 못 옮긴다고 적음",
          "shell 층이 섞이지 않았을 때 층 전부를 담은 새 세트로(STYP 3→2)" in rst and
          "shell 층이 섞이면 옮기지 않고" in rst,
          [l for l in rst.splitlines() if "STYP 3" in l])
    auto = open(os.path.join(tmp, "box.k")).read().replace(
        "*END", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE\n"
                "$#   ssid      msid     sstyp     mstyp\n"
                "         1         0         3         0\n"
                "       0.0       0.0       0.0       0.0       0.0         0       0.0       0.0\n"
                "       1.0       1.0       0.0       0.0       1.0       1.0       1.0       1.0\n*END")
    open(os.path.join(tmp, "box_auto.k"), "w").write(auto)
    open(os.path.join(tmp, "rs_auto.yaml"), "w").write(
        "base_model: box_auto.k\noutput: rs_auto\n" + RS_OPS)
    rc, out = run(binary, tmp, "restack", "rs_auto.yaml")
    check("restack: solid 층이면 비-tied 접촉을 층 전부의 세트로 옮긴다(STYP 3→2, rc=0)",
          rc == 0 and "(STYP 3→2)" in out and
          "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE (moved)" in out, f"rc={rc} {out[-300:]}")
    open(os.path.join(tmp, "rs_auto_sh.yaml"), "w").write(
        "base_model: box_auto.k\noutput: rs_auto_sh\n" +
        RS_OPS.replace("    direction: z\n", "    direction: z\n    element_type: shell\n"))
    rc, out = run(binary, tmp, "restack", "rs_auto_sh.yaml")
    check("restack: shell 층이면 그 접촉을 옮기지 않고 left 로 남겨 rc=1",
          rc == 1 and "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE (left)" in out and
          "shell 층이 섞여" in out, f"rc={rc} {out[-300:]}")

    # help merge 사례는 rc=0 이어야 한다 — three_layer.k 의 *MAT_ADD_THERMAL_EXPANSION 이 죽은 PID 를
    # 가리키지만 merge 는 그 계수를 합친 파트의 카드에 섞고 지우므로 못 옮긴 자리가 남지 않는다.
    check("merge: 사례가 rc=0 이고 *MAT_ADD_THERMAL_EXPANSION 을 섞고 지운다고 적음",
          "못 옮긴 자리가 없어 rc=0 이다" in mrg and "MAT_ADD_THERMAL_EXPANSION" in mrg,
          [l for l in mrg.splitlines() if "rc=0" in l])
    mdir = os.path.join(tmp, "mg")
    os.makedirs(os.path.join(mdir, "examples", "merge"), exist_ok=True)
    shutil.copy(os.path.join(REPO, "examples", "merge", "three_layer.k"),
                os.path.join(mdir, "examples", "merge", "three_layer.k"))
    open(os.path.join(mdir, "merge.yaml"), "w").write(
        "model: examples/merge/three_layer.k\noutput: three_layer_merged.k\n"
        'direction: z\nmethod: vrh\nmerge:\n  - pids: [1, 2, 3]\n    name: "Homogenized_Stack"\n')
    rc, out = run(binary, mdir, "merge", "merge.yaml")
    check("merge: help 사례가 실제로 rc=0 이고 '옮김' 으로 보고된다",
          rc == 0 and "*MAT_ADD_THERMAL_EXPANSION (moved)" in out and
          os.path.exists(os.path.join(mdir, "three_layer_merged.k")), f"rc={rc} {out[-400:]}")

    print("[restack 재질 카드 — 숫자 MID·빠진 제목 줄·강체 거부]")
    check("restack: 숫자 MID 를 그대로 쓰고 충돌하면 새 번호를 준다고 적음",
          "material MID 90 is already in use -> assigned MID 91" in rst,
          [l for l in rst.splitlines() if "MID 90" in l])
    NUM_MID = ("    layers:\n      - thickness: 0.5\n        material_card: |\n"
               "          *MAT_ELASTIC\n          $#     mid        ro         e        pr\n"
               "                  90  7.85E-09  2.10E+05       0.3\n"
               "      - thickness: 0.5\n        material_card: |\n"
               "          *MAT_ELASTIC\n          $#     mid        ro         e        pr\n"
               "                  90  1.20E-09  3.00E+03      0.45\n")
    open(os.path.join(tmp, "rs_num.yaml"), "w").write(
        "base_model: box.k\noutput: rs_num\noperations:\n  - type: restack\n    target_pid: 1\n"
        "    direction: z\n" + NUM_MID)
    rc, out = run(binary, tmp, "restack", "rs_num.yaml")
    made = open(os.path.join(tmp, "rs_num.k")).read() if rc == 0 else ""
    check("restack: 숫자 MID 90 을 그대로 쓰고 충돌한 층은 91 을 받는다",
          rc == 0 and "material MID 90 is already in use -> assigned MID 91" in out and
          "        90  7.85E-09" in made and "        91  1.20E-09" in made,
          f"rc={rc} {out[-300:]}")

    check("restack: *MAT_..._TITLE 에 제목 줄이 없으면 채워 준다고 적음",
          "제목 줄이 없으면" in rst and "Restack Layer N" in rst,
          [l for l in rst.splitlines() if "제목 줄" in l])
    NO_TITLE = ("    layers:\n      - thickness: 0.5\n        material_card: |\n"
                "          *MAT_ELASTIC_TITLE\n"
                "          $#     mid        ro         e        pr\n"
                "              MID001  7.85E-09  2.10E+05       0.3\n")
    open(os.path.join(tmp, "rs_nt.yaml"), "w").write(
        "base_model: box.k\noutput: rs_nt\noperations:\n  - type: restack\n    target_pid: 1\n"
        "    direction: z\n" + NO_TITLE)
    rc, out = run(binary, tmp, "restack", "rs_nt.yaml")
    nt = open(os.path.join(tmp, "rs_nt.k")).read() if rc == 0 else ""
    check("restack: 제목 줄 없는 *MAT_..._TITLE 은 [WARN] 뒤 제목을 채워 데이터 줄을 지킨다",
          rc == 0 and "[WARN]" in out and "no title line" in out and
          "*MAT_ELASTIC_TITLE\nRestack Layer 1\n" in nt, f"rc={rc} {out[-300:]}")

    check("restack: 강체 파트를 거절한다고 적음",
          "강체" in rst and "*MAT_RIGID" in rst and "rc=1 로 거절한다" in rst,
          [l for l in rst.splitlines() if "강체" in l])
    rigid = open(os.path.join(tmp, "box.k")).read().replace("*MAT_ELASTIC", "*MAT_RIGID", 1)
    open(os.path.join(tmp, "box_rigid.k"), "w").write(rigid)
    open(os.path.join(tmp, "rs_rigid.yaml"), "w").write(
        "base_model: box_rigid.k\noutput: rs_rigid\n" + RS_OPS)
    rc, out = run(binary, tmp, "restack", "rs_rigid.yaml")
    check("restack: 강체 파트는 rc=1 로 거절하고 출력을 쓰지 않는다",
          rc == 1 and "cannot restack a rigid part" in out and
          not os.path.exists(os.path.join(tmp, "rs_rigid.k")), f"rc={rc} {out[-300:]}")

    check("restack: 새 층이 ELFORM·HGID·TMID 를 물려받는다고 적음",
          "ELFORM" in rst and "HGID·TMID" in rst,
          [l for l in rst.splitlines() if "ELFORM" in l])
    e2 = open(os.path.join(tmp, "box.k")).read().replace(
        "*SECTION_SOLID\n$#   secid    elform\n         1         1\n",
        "*SECTION_SOLID\n$#   secid    elform\n         1         2\n", 1)
    open(os.path.join(tmp, "box_e2.k"), "w").write(e2)
    open(os.path.join(tmp, "rs_e2.yaml"), "w").write(
        "base_model: box_e2.k\noutput: rs_e2\n" + RS_OPS)
    rc, out = run(binary, tmp, "restack", "rs_e2.yaml")
    elf = [l for l in (open(os.path.join(tmp, "rs_e2.k")).read().splitlines() if rc == 0 else [])]
    secs = [elf[i + 2] for i, l in enumerate(elf) if l.strip() == "*SECTION_SOLID" and i + 2 < len(elf)]
    check("restack: 원 ELFORM 2 가 새 층 *SECTION_SOLID 로 이어진다",
          rc == 0 and len(secs) >= 2 and all(s.split()[-1] == "2" for s in secs),
          f"rc={rc} {secs[:4]}")

    print("[--help 공통 규칙 — restack·merge 의 죽은 PID 참조 한 줄]")
    check("공통 규칙: restack·merge 의 참조 이관과 rc=1 을 한 줄로 적음",
          "restack·merge 는 비운 PID 를 가리키던 자리를 옮기고" in rules and
          "pid_refs: warn" in rules, rules[:1600])

    print("[재질 카드 제목 줄 자동 보충이 닿는 범위 — 문구의 조건과 실제가 같은가]")
    # 제목 자리 줄이 '빈 칸을 뺀 모든 칸이 수이고 두 칸 이상' 이면 데이터 줄로 보고 제목 누락으로 판정한다.
    # 예전엔 '데이터 줄이 하나뿐인 카드' 로 한정돼 *MAT_RIGID_TITLE 을 제목 없이 넣으면
    # *PART 의 mid 가 조용히 바뀌고 cmo 칸까지 덮여 나갔다. 문구와 실제 동작을 함께 잠근다.
    check("restack help: 제목 줄 자동 보충 조건을 '모든 칸이 수' 로 적는다",
          "하나뿐인 카드에서만" not in rst and ("모든 칸이 수" in rst or "칸이 수" in rst),
          [l for l in rst.splitlines() if "제목 줄" in l])

    MAT1 = ("*MAT_ELASTIC_TITLE\n$#     mid        ro         e        pr\n"
            "        71  7.85E-09  2.10E+05       0.3\n")
    MAT2 = ("*MAT_ELASTIC_TITLE\n$#     mid        ro         e        pr\n"
            "        72  1.20E-09  3.00E+03      0.45\n")

    def layers(*cards):
        out = "    layers:\n"
        for c in cards:
            out += "      - thickness: 0.5\n        material_card: |\n"
            out += "".join("          " + l + "\n" for l in c.strip("\n").split("\n"))
        return out

    open(os.path.join(tmp, "t1.yaml"), "w").write(
        "base_model: box.k\noutput: t1\noperations:\n  - type: restack\n"
        "    target_pid: 1\n    direction: z\n" + layers(MAT1, MAT2))
    rc, out = run(binary, tmp, "restack", "t1.yaml")
    t1 = open(os.path.join(tmp, "t1.k")).read() if rc == 0 else ""
    check("한 줄짜리 *MAT_..._TITLE: 제목 줄을 채우고 카드의 숫자 MID 를 *PART 가 그대로 쓴다",
          rc == 0 and "had no title line" in out and "Restack Layer 1" in t1 and
          t1.count("*MAT_ELASTIC_TITLE") == 2 and
          "\n         2         2        71\n" in t1 and
          "\n         3         3        72\n" in t1,
          f"rc={rc} cards={t1.count('*MAT_ELASTIC_TITLE')} {out[-200:]}")

    # 데이터 줄 2 개 + 제목 줄 없음 → 제목 자리 줄이 '모든 칸이 수' 면 데이터 줄로 보고 제목 누락으로 판정한다.
    # 예전엔 탐지하지 못해 첫 데이터 줄이 제목으로 먹히고 둘째 줄(cmo con1 con2)이 데이터로 읽혀
    # cmo 칸이 새 MID 로 덮어써졌다(강체 구속이 조용히 깨졌다).
    RIG = ("*MAT_RIGID_TITLE\n$#     mid        ro         e        pr\n"
           "        90  7.85E-09  2.10E+05       0.3\n"
           "$#     cmo      con1      con2\n         1         7         7\n")
    open(os.path.join(tmp, "t2.yaml"), "w").write(
        "base_model: box.k\noutput: t2\noperations:\n  - type: restack\n"
        "    target_pid: 1\n    direction: z\n" + layers(RIG, MAT2))
    rc, out = run(binary, tmp, "restack", "t2.yaml")
    t2 = open(os.path.join(tmp, "t2.k")).read() if rc == 0 else ""
    check("데이터 줄 2 개 + 제목 줄 없음도 탐지해 제목을 채우고 숫자 MID 를 지킨다",
          rc == 0 and "Restack layer 1: *MAT_..._TITLE card had no title line" in out and
          "\n         2         2        90\n" in t2 and
          "\n         1         7         7\n" in t2,   # cmo 칸이 덮이지 않았다
          f"rc={rc} {out[-300:]}")
    RIG_TITLED = RIG.replace("*MAT_RIGID_TITLE\n", "*MAT_RIGID_TITLE\n7075-T6 aluminum\n")
    open(os.path.join(tmp, "t3.yaml"), "w").write(
        "base_model: box.k\noutput: t3\noperations:\n  - type: restack\n"
        "    target_pid: 1\n    direction: z\n" + layers(RIG_TITLED, MAT2))
    rc, out = run(binary, tmp, "restack", "t3.yaml")
    t3 = open(os.path.join(tmp, "t3.k")).read() if rc == 0 else ""
    check("글자가 섞인 진짜 제목은 제목으로 남긴다 (오탐 없음)",
          rc == 0 and "Restack layer 1: *MAT_..._TITLE card had no title line" not in out and
          "7075-T6 aluminum" in t3 and "\n         2         2        90\n" in t3,
          f"rc={rc} {out[-300:]}")

    print("[*SET_PART_COLUMN 은 8개/줄 규칙이 아니라 층마다 한 줄]")
    col = open(os.path.join(tmp, "box.k")).read().replace(
        "*END", "*SET_PART_COLUMN\n$#     sid\n       500\n"
                "$#    pid1        a1        a2        a3\n"
                "         1       1.5       2.5       3.5\n"
                "*DATABASE_HISTORY_PART_SET\n$#     sid\n       500\n*END")
    open(os.path.join(tmp, "box_col.k"), "w").write(col)
    open(os.path.join(tmp, "rs_col.yaml"), "w").write(
        "base_model: box_col.k\noutput: rs_col\noperations:\n  - type: restack\n"
        "    target_pid: 1\n    direction: z\n" + layers(MAT1, MAT2))
    rc, out = run(binary, tmp, "restack", "rs_col.yaml")
    body = open(os.path.join(tmp, "rs_col.k")).read() if os.path.exists(
        os.path.join(tmp, "rs_col.k")) else ""
    # 덱 머리 $ KOOREMAPPER-PIDREF 블록도 카드 이름을 되읊으므로 실제 카드(줄머리 '*')부터 자른다
    seg = body.split("\n*SET_PART_COLUMN", 1)[-1].split("\n*DATABASE_HISTORY_PART_SET", 1)[0]
    rows = [l for l in seg.splitlines() if l.strip() and not l.strip().startswith("$")
            and l.split()[:1] in (["2"], ["3"]) and len(l.split()) == 4]
    check("restack: *SET_PART_COLUMN 은 층마다 한 줄로 늘고 딸린 칸을 그대로 복사한다",
          rc == 0 and len(rows) == 2 and all(r.split()[1:] == ["1.5", "2.5", "3.5"] for r in rows),
          f"rc={rc} rows={rows}")
    check("restack help: *SET_PART_COLUMN 을 8개/줄 규칙과 따로 적음",
          "*SET_PART_COLUMN 은 딸린 칸이 있어" in rst,
          [l for l in rst.splitlines() if "SET_PART_COLUMN" in l])

    print("[merge 의 *ELEMENT_MASS — manual 이 정상, 2번째 칸 덮어쓰기는 미수정 결함]")
    mk = os.path.join(REPO, "examples", "merge", "three_layer.k")
    if not os.path.exists(mk):
        print("  SKIP: examples/merge/three_layer.k 없음")
    else:
        base = open(mk).read()
        MY = "model: em.k\noutput: em_out.k\ndirection: z\nmethod: vrh\nmerge:\n  - pids: [1, 2, 3]\n"
        # (가) 2번째 칸이 죽은 PID 가 아닌 흔한 경우 → manual, 본문 그대로
        open(os.path.join(tmp, "em.k"), "w").write(base.replace(
            "*END", "*ELEMENT_MASS\n$#    eid       id             mass       pid\n"
                    "      9001       11       1.50000E-3         1\n*END"))
        open(os.path.join(tmp, "em.yaml"), "w").write(MY)
        rc, out = run(binary, tmp, "merge", "em.yaml")
        em = open(os.path.join(tmp, "em_out.k")).read() if os.path.exists(
            os.path.join(tmp, "em_out.k")) else ""
        check("merge: *ELEMENT_MASS 는 manual 로 남고 본문을 바꾸지 않는다",
              "*ELEMENT_MASS (manual)" in out and "      9001       11       1.50000E-3         1" in em,
              f"rc={rc} {out[-200:]}")
        # (나) 2번째 칸(= LS-DYNA 의 노드 ID)이 죽은 PID 와 같은 번호면 덮어쓴다 — 미수정 결함
        open(os.path.join(tmp, "em.k"), "w").write(base.replace(
            "*END", "*ELEMENT_MASS\n$#    eid       id             mass       pid\n"
                    "      9001        2       1.50000E-3       999\n*END"))
        rc, out = run(binary, tmp, "merge", "em.yaml")
        em = open(os.path.join(tmp, "em_out.k")).read() if os.path.exists(
            os.path.join(tmp, "em_out.k")) else ""
        # 2번째 칸(노드 ID)이 죽은 PID 와 같은 번호여도 건드리지 않는다 — 칸 자리가 변형마다 달라
        # merge 에서도 옮기지 않기로 했다(예전엔 노드 ID 를 합친 PID 로 덮어썼다).
        # manual 로 남으므로 strict 기본에서는 rc=1 이다(덱은 쓴다) — 조용히 옮기는 것보다 낫다
        check("merge: 2번째 칸이 죽은 PID 와 같아도 노드 ID 를 덮어쓰지 않는다",
              rc == 1 and "*ELEMENT_MASS (moved)" not in out and
              "      9001        2       1.50000E-3       999" in em,
              f"rc={rc} {out[-200:]}")
        check("매뉴얼·lat.md·help 가 '두 op 모두 manual' 로 적음",
              "미수정 결함" not in open(os.path.join(REPO, "docs", "KooRemapper_Manual.md")).read() and
              "미수정 결함" not in open(os.path.join(REPO, "lat.md", "commands", "restack.md")).read() and
              "미수정 결함" not in mrg)

    print("[formstrain 의 출력 카드 — *INITIAL_STRESS_SHELL 의 EPS 칸(2026-12-03 문서 바로잡음)]")
    fs_help = help_text(binary, "formstrain")
    open(os.path.join(tmp, "fs.yaml"), "w").write(
        "base_model: %s\noutput: fs\noperations:\n  - type: formstrain\n" % os.path.join(REPO, "examples", "formstrain", "bent_shell.k"))
    rc, out = run(binary, tmp, "formstrain", "fs.yaml")
    dyn = open(os.path.join(tmp, "fs.dynain")).read() if os.path.exists(os.path.join(tmp, "fs.dynain")) else ""
    check("formstrain: 산출은 *INITIAL_STRESS_SHELL(EPS 칸) · *INITIAL_STRAIN_SHELL 없음",
          rc == 0 and "*INITIAL_STRESS_SHELL" in dyn and "*INITIAL_STRAIN_SHELL" not in dyn, f"rc={rc} {out[-200:]}")
    head = fs_help.splitlines()[1] if len(fs_help.splitlines()) > 1 else ""
    check("formstrain: help 머리 · 예제 주석이 *INITIAL_STRESS_SHELL 로 적음(예전 *INITIAL_STRAIN_SHELL)",
          "*INITIAL_STRESS_SHELL" in head and "Embed *INITIAL_STRESS_SHELL" in fs_help
          and "Embed *INITIAL_STRAIN_SHELL" not in fs_help, head)
    man = open(os.path.join(REPO, "docs", "KooRemapper_Manual.md"), encoding="utf-8").read()
    sec = man[man.index("## 15. formstrain"):man.index("## 16. convert")]
    check("formstrain: 설명서 §15 가 *INITIAL_STRESS_SHELL 의 EPS 칸으로 출력한다고 적음",
          "`*INITIAL_STRESS_SHELL` 의 EPS 칸" in sec and "`*INITIAL_STRAIN_SHELL`(초기 변형률)로 출력" not in sec, sec[:300])

    print("[battery swell · bare — 준정적 과도해석(이완 단계가 없다 · 2026-12-23 문서 바로잡음)]")
    for mode in ("swell", "bare"):
        open(os.path.join(tmp, "bt.yaml"), "w").write("output: bt_%s\nmodel_type: stacked\ntier: -1\nphase: 1\nmode: %s\ngeometry:\n  n_unit_cells: 1\ndr_endtim: 0.0075\n" % (mode, mode))
        rc, out = run(binary, tmp, "battery", "bt.yaml")
        name = [n for n in os.listdir(tmp) if n.startswith("bt_" + mode) and n.endswith(".k")]
        L = [l for l in open(os.path.join(tmp, name[0]), errors="replace").read().split("\n") if l[:1] != "$"] if name else []
        flag = [L[i + 1][70:80].strip() for i, l in enumerate(L) if l == "*CONTROL_DYNAMIC_RELAXATION"]
        sidr = {L[i + 2][10:20].strip() for i, l in enumerate(L) if l == "*DEFINE_CURVE_TITLE"}
        end = [float(L[i + 1][:10]) for i, l in enumerate(L) if l == "*CONTROL_TERMINATION"]
        check("battery %s: 이완 카드의 IDRFLG 0 · 곡선 SIDR 0 뿐 · ENDTIM = dr_endtim — 설명서 · 도움말의 「준정적 과도해석」" % mode,
              rc == 0 and flag == ["0"] and sidr <= {"0"} and end == [0.0075], f"rc={rc} {flag} {sidr} {end} {out[-200:]}")
    check("battery: 도움말이 「준정적 과도해석」 이라고 적고 「스웰링 DR」 이라고 하지 않는다",
          "준정적 과도해석" in help_text(binary, "battery") and "스웰링 DR" not in help_text(binary, "battery"))

    print("[squeeze 의 BOM · matdb 의 database 폴더 · wrap 의 E · nu — 글과 실제 동작이 같은가(2026-12-26)]")
    def body(path):   # 산출의 글 — 쓴 시각 줄은 뺀다
        return [l for l in open(path, encoding="utf-8", errors="replace").read().split("\n") if not l.startswith("$ Date")] if os.path.exists(path) else None
    sq = "parts:\n  - pid: 1\n    eps_x: -0.01\nmaterial:\n  E: 210000.0\n  nu: 0.3\n"
    got = {}
    for tag, head in (("plain", b""), ("bom", b"\xef\xbb\xbf")):
        open(os.path.join(tmp, "sq_b.yaml"), "wb").write(head + sq.encode())   # 산출의 머리에 설정 이름이 적힌다
        rc, out = run(binary, tmp, "squeeze", "box.k", "sq_b.yaml", "sq_out")
        got[tag] = (rc, body(os.path.join(tmp, "sq_out.k")), body(os.path.join(tmp, "sq_out.dynain")))
    check("squeeze: 설정에 BOM 이 붙어도 rc 0 · 산출이 같다", got["bom"][0] == 0 and None not in got["bom"] and got["bom"] == got["plain"], (got["bom"][0], got["plain"][0]))
    check("squeeze: 도움말이 BOM 을 막는다고 하지 않는다", "BOM 없이 저장할 것" not in help_text(binary, "squeeze"))
    for d in ("cfg/sub", "elsewhere"):
        os.makedirs(os.path.join(tmp, d))
    shutil.copy(os.path.join(REPO, "materials", "material_db.json"), os.path.join(tmp, "cfg", "sub", "db.json"))
    shutil.copy(os.path.join(tmp, "box.k"), os.path.join(tmp, "cfg", "box.k"))
    open(os.path.join(tmp, "cfg", "m.yaml"), "w").write("model: box.k\noutput: m_out.k\nmat_type: MAT_ELASTIC\nmaterials:\n  - mid: 1\n    match: SUS304\ndatabase: sub/db.json\n")
    rc, out = run(binary, os.path.join(tmp, "elsewhere"), "matdb", "../cfg/m.yaml")
    check("matdb: 폴더가 붙은 database 는 YAML 폴더에서 찾는다", rc == 0 and os.path.exists(os.path.join(tmp, "cfg", "m_out.k")), out[-200:])
    line = [l for l in help_text(binary, "matdb").splitlines() if "database 를 적으면" in l]
    check("matdb: 도움말의 그 줄이 YAML 폴더 기준이라고 적는다", len(line) == 1 and "YAML 폴더 기준" in line[0] and "작업 폴더 기준" not in line[0], line)
    shutil.copy(os.path.join(REPO, "examples", "wrap", "cylinder_2layer.k"), os.path.join(tmp, "cyl.k"))
    got = {}
    for tag, mat in (("none", ""), ("top", "E: 210000.0\nnu: 0.3\n"), ("block", "material:\n  E: 1000.0\n  nu: 0.1\n")):
        open(os.path.join(tmp, "wr_%s.yaml" % tag), "w").write("model: cyl.k\noutput: wr_out\ntarget_pid: [1, 2]\naxis: z\ntension: 100.0\n" + mat)
        rc, out = run(binary, tmp, "wrap", "wr_%s.yaml" % tag)
        got[tag] = (rc, body(os.path.join(tmp, "wr_out.k")), body(os.path.join(tmp, "wr_out.dynain")))
    check("wrap: E · nu 를 빼거나 어디에 적어도 산출이 같다", got["none"][0] == 0 and got["none"][2] and got["none"] == got["top"] == got["block"], {k: v[0] for k, v in got.items()})
    import json
    cat = json.load(open(os.path.join(REPO, "platform", "core", "kooremapper_core", "catalog_data.json"), encoding="utf-8"))
    def ops(o):   # 카탈로그 안의 op 정의
        kids = o.values() if isinstance(o, dict) else o if isinstance(o, list) else ()
        return ([o] if isinstance(o, dict) and "params" in o and "notes" in o else []) + [x for v in kids for x in ops(v)]
    notes = [o["notes"] for o in ops(cat) if o.get("name") == "wrap"]
    check("wrap: 카탈로그가 E · nu 를 맨 위에 꼭 적으라고 하지 않는다", len(notes) == 1 and "MUST be specified" not in notes[0] and "required if" not in notes[0], notes[:1])
    import math
    pos, cell, kw = {}, {}, ""   # 이 예제의 요소 줄은 빈칸으로 가른 꼴이다
    for l in open(os.path.join(tmp, "wr_out.k"), errors="replace"):
        f = l.split()
        if l[:1] == "*":
            kw = f[0]
        elif l[:1] != "$" and f and kw == "*NODE":
            pos[int(f[0])] = (float(f[1]), float(f[2]))
        elif l[:1] != "$" and f and kw == "*ELEMENT_SOLID":
            cell[int(f[0])] = (int(f[1]), [int(v) for v in f[2:10]])
    L = [l for l in open(os.path.join(tmp, "wr_out.dynain"), errors="replace").read().splitlines() if l[:1] not in "$*"]
    sig = {int(a[:10]): [float(b_[i:i + 10]) for i in range(0, 60, 10)] for a, b_ in zip(L[::2], L[1::2])}
    use = [n for _, ns in cell.values() for n in ns]
    c0, c1 = (sum(pos[n][i] for n in use) / len(use) for i in (0, 1))
    far = lambda n: math.hypot(pos[n][0] - c0, pos[n][1] - c1)
    mean = {p: sum(v) / len(v) for p in (1, 2) for v in [[far(n) for q, ns in cell.values() if q == p for n in ns]]}
    off = 0.0
    for e, (p, ns) in cell.items():   # 글의 식 — 후프 = tension / 반지름 폭 · 반지름 = -(tension / R)(N - k) / N · 축 0
        hoop, rad = 100.0 / (max(map(far, ns)) - min(map(far, ns))), -100.0 / mean[p] * (2 - (p - 1)) / 2
        th = math.atan2(sum(pos[n][1] for n in ns) / 8 - c1, sum(pos[n][0] for n in ns) / 8 - c0)
        s, c = math.sin(th), math.cos(th)
        want = (hoop * s * s + rad * c * c, hoop * c * c + rad * s * s, 0, (hoop - rad) * s * c, 0, 0)
        off = max([off] + [abs(a - b_) / hoop for a, b_ in zip(want, sig[e])])
    check("wrap: 산출이 글의 식과 같다 — 후프 = tension ÷ 반지름 방향 폭(요소 %d 개 · 가장 큰 차이 %.1e)" % (len(sig), off), len(sig) == len(cell) > 0 and off < 1e-3, off)
    desc = [k["desc"] for o in ops(cat) if o.get("name") == "wrap" for k in o["keys"] if k["path"] == "tension"]
    check("wrap: 카탈로그 · 도움말이 tension 을 축 방향 길이당 힘이라 적는다(반지름 두께당 힘이 아니다)",
          len(desc) == 1 and "per unit axial length" in desc[0] and "per unit radial" not in desc[0] and "축 방향 길이당 힘" in help_text(binary, "wrap"), desc)

    print("[bend 의 두 mode — 글이 말하는 응력의 부호가 산출과 같은가(2026-12-26)]")
    def layers(path):   # 위 층 · 아래 층 요소의 σxx — *INITIAL_STRESS_SOLID 의 둘째 줄 첫 칸
        z, el, st, kw, eid = {}, {}, {}, "", 0
        for l in open(path, errors="replace").read().splitlines():
            if l[:1] == "*":
                kw = l.split()[0]
            elif l[:1] == "$" or not l.strip():
                continue
            elif kw == "*NODE":
                z[int(l[:8])] = float(l[40:56])
            elif kw == "*ELEMENT_SOLID":
                el[int(l[:8])] = [int(l[i:i + 8]) for i in range(16, 80, 8)]
            elif kw == "*INITIAL_STRESS_SOLID":
                if eid:
                    st[eid] = float(l[:10])
                eid = 0 if eid else int(l[:10])
        low = {e: min(z[n] for n in ns) for e, ns in el.items()}
        return [[st[e] for e in sorted(st) if (low[e] > 0.5) == up] for up in (True, False)]
    got = {}
    shutil.copy(os.path.join(tmp, "box.k"), os.path.join(tmp, "flat.k"))
    for mode in ("deform", "stress"):   # w = 0.0001 x1^2 — 위로 오목. 위쪽이 눌리는 굽힘이다
        open(os.path.join(tmp, "bd.yaml"), "w").write("model: flat.k\noutput: bd_%s\ndynain_embed: true\ntarget_pid: 1\nplane: xy\nmode: %s\nsource: formula\nexpression: \"0.0001*x1*x1\"\n" % (mode, mode))
        rc, out = run(binary, tmp, "bend", "bd.yaml")
        got[mode] = layers(os.path.join(tmp, "bd_%s.k" % mode)) if rc == 0 else [[], []]
    (du, dl), (su, sl) = got["deform"], got["stress"]
    check("bend: deform 의 응력은 그 굽힘과 같다(오목한 위쪽이 눌림) · stress 는 부호가 반대다",
          len(du) == len(dl) == len(su) == len(sl) == 50 and max(du) < 0 < min(dl) and max(sl) < 0 < min(su), {k: [v[0][:2], v[1][:2]] for k, v in got.items()})
    says = {"help bend": help_text(binary, "bend"), "help assemble": help_text(binary, "assemble"), "설명서 §13": man[man.index("## 13. bend"):man.index("## 14. indent")],
            "카탈로그 bend": json.dumps([o for o in ops(cat) if o.get("name") == "bend"], ensure_ascii=False)}
    wrong = {k: [w for w in ("역응력", "reverse stress", "backward prestress", "locks in place", "shape locked", "backward pre-stress") if w in v] for k, v in says.items()}
    check("bend: 어느 글도 deform 의 응력을 거꾸로라거나 굽은 꼴이 붙든다고 하지 않는다", not any(wrong.values()) and len(says["카탈로그 bend"]) > 500, wrong)
    check("bend: help 와 설명서가 오목한 쪽이 눌린다 · 부호가 반대다라고 적는다", all("오목한 쪽이 눌" in says[k] and "반대" in says[k] for k in ("help bend", "설명서 §13")))

    print("[HelpCatalogData.inc 가 ops_help.py 와 같은지]")
    p = subprocess.run([sys.executable, os.path.join(REPO, "tools", "help", "gen_help_cpp.py"), "--check"],
                       capture_output=True, text=True)
    check("gen_help_cpp.py --check: .inc 가 정본과 같음", p.returncode == 0, p.stdout + p.stderr)

    print()
    if FAILS:
        print(f"FAIL {len(FAILS)}")
        for f in FAILS:
            print("  -", str(f)[:300])
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
