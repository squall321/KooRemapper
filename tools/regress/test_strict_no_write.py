#!/usr/bin/env python3
# --strict-no-write(YAML strict_no_write: true)가 pid_refs strict 에서 못 옮긴 자리가 남으면 덱 · dynain · IGA 를 하나도 쓰지 않는지 보는 회귀 시험
"""`--strict-no-write` · `strict_no_write: true` (2026-12-03 · D18 사용자 결정 「플래그로만 켜기」 · 덱 계약 2차 계획 P1-11).

왜 이 시험이 있나.

  pid_refs: strict(기본)에서 restack · merge 가 비운 PID · 지운 요소 · 지운 노드를 아직 가리키는 자리가 남으면 rc 1 이지만 덱은 쓴다
  (덱 머리의 `$ KOOREMAPPER-PIDREF` 블록이 목록이다). rc 를 안 보는 소비자가 그 덱을 집어 갈 수 있다. 새 플래그를 주면 덱 · dynain ·
  IGA 를 하나도 쓰지 않고 rc 1 · 목록은 콘솔로 낸다. 플래그가 없으면 오늘과 같다(덱을 쓰고 rc 1). warn 은 그대로(rc 0 · 덱 씀).

무엇을 보나 — op 마다(restack · merge · assemble 안의 restack · merge · cnrb2spring).
  N-1 플래그 없음 — 오늘과 같다(restack · merge · assemble 은 덱을 쓰고 rc 1 · cnrb2spring 은 원래부터 쓰지 않고 rc 1)
  N-2 ★`--strict-no-write` — rc 1 · 산출 파일(덱 · dynain)이 하나도 없다 · 이미 있던 산출은 그대로 · 콘솔의 `$ KOOREMAPPER-PIDREF` 줄이
      플래그 없는 덱 머리 블록과 같다(cnrb2spring 은 warn 덱의 PIDREF · SETREF 블록과) · 마지막 [ERROR] 줄이 플래그를 말한다
  N-3 ★YAML `strict_no_write: true` — N-2 와 같다
  N-4 pid_refs: warn + 플래그 — 오늘과 같다(rc 0 · 덱 씀)
  N-5 못 옮긴 자리가 없는 덱 + 플래그 — rc 0 · 덱이 플래그 없는 산출과 바이트로 같다
  N-6 `strict_no_write: maybe` — rc 1(참 · 거짓으로 못 읽는다) · 덱 없음
  assemble 은 restack 뒤에 다른 파트의 squeeze(초기응력 → .dynain)를 두어 dynain 도 안 쓰는지 본다(같은 파트를 squeeze → restack 하면
  응력을 낸 요소가 지워져 rc 1 이다 — 2026-12-23).
  S-1 ★assemble 의 곁 파일(2026-12-03 · D18 사용자 결정 「이번 실행이 쓴 것은 지운다」) — restack 앞에 warpage 진단 셋(debug_prefix
      dbg/warp — 없는 폴더를 만든다)과 battery 덱(*INCLUDE)을 두고 --strict-no-write 로 멈추면 이 실행이 쓴 셋 · 덱 · 만든 폴더를 지우고
      「지움: …」 목록을 낸다(예전엔 남았다). 실행 전부터 있던 곁 파일(미리 둔 battery 덱)은 지우지 않고 「남김: …」. 마지막 줄은
      그대로 [ERROR]. 플래그가 없으면 곁 파일은 그대로 남는다(덱도 쓰고 rc 1)
  N-7 ★모르는 플래그(`--strict-nowrite` 오타 · `-x`) — 네 명령 모두 rc 1 · 「Unknown option: <플래그>」 · 아무것도 쓰지 않는다(2026-12-04 · 리뷰 —
      예전엔 설정 경로 뒤의 오타를 말없이 버려 플래그 없이 돌았다 · extract-surface · neutralaxis 의 모르는 플래그와 같은 규칙)
  N-8 ★operations[] 항목 안의 `strict_no_write: true` — 맨 위 키라 항목 안에서는 읽지 않는다 · 경고 한 줄 「맨 위 키 strict_no_write 는
      operations[] 항목 안에서 읽지 않는다」(D12 꼴 · 예전엔 아는 키라 말없이 버렸다) · 플래그 없는 것과 같이 덱을 쓰고 rc 1 ·
      다섯 키(strict_no_write · base_model · dynamic_relaxation · dynain_embed · flatten_includes) 모두 키마다 한 줄이고 글에 「맨 위로
      옮겨라」(사용자 결정 2026-12-04 「경고만」 — rc 그대로)
  S-2 ★곁 파일 자리(2026-12-04 · 리뷰) — 진단 셋 자리에 미리 둔 끊긴 링크는 남기고(「남김」) 그 링크로 이 실행이 만든 파일은 지운다(예전엔
      링크를 지우고 만든 파일은 남겼다) · 같은 셋을 두 이름(dw/x · ./dw/x)으로 쓰면 하나로 보아 다 지운다(예전엔 뒤 이름을 「실행 전부터
      있던 것」 으로 보아 남겼다) · 실행 전부터 있던 셋을 두 이름으로 쓰면 다 남긴다

  S-3 ★처리 실패로 멈춰도(2026-12-04 · δ4 탐침 snw_attack G) — restack(못 옮긴 자리) → battery → merge(pid_refs: warn · 없는 PID 77 · 78
      — 실패)에서 --strict-no-write 면 이 실행이 쓴 battery 덱을 지우고 「지움」 목록 · 마지막 줄 [ERROR](예전엔 남았다) · 실행 전부터
      있던 battery 덱은 「남김」 · 플래그 없으면 예전 그대로 남는다

usage: test_strict_no_write.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from test_pidref_detect import BOX, RESTACK_YAML, REF_CARDS   # noqa: E402 — 그 시험의 덱 · 설정 그대로
from test_cnrb2spring import shell_deck                       # noqa: E402

FAILS, OKS = [], []
SENTINEL = "기존 산출 — 건드리면 안 된다\n"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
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


def block(text, tags=("$ KOOREMAPPER-PIDREF",)):
    return [l.rstrip() for l in text.splitlines() if l.startswith(tags)]


def last_line(out):
    ls = [l for l in out.splitlines() if l.strip()]
    return ls[-1] if ls else ""


def outputs(d, stem):
    return sorted(f for f in os.listdir(d) if f.startswith(stem) and (f.endswith(".k") or f.endswith(".dynain")))


def case(binary, root, tag, prepare, cmd, yaml_of, stem, tags=("$ KOOREMAPPER-PIDREF",), writes_without_flag=True,
         ref_block_from=None):
    """prepare(d) 로 덱을 차리고 yaml_of(extra) 로 설정을 쓴 뒤 N-1 ~ N-4 · N-6 을 돈다."""
    print("[%s]" % tag)
    d = os.path.join(root, tag)
    os.makedirs(d)
    prepare(d)
    # N-1 플래그 없음
    write(os.path.join(d, "n1.yaml"), yaml_of("", stem + "1"))
    rc, out = run(binary, d, cmd, "n1.yaml")
    made = outputs(d, stem + "1")
    if writes_without_flag:
        check("%s N-1 플래그 없음 — rc 1 · 덱을 쓴다(오늘과 같다)" % tag, rc == 1 and any(f.endswith(".k") for f in made), (rc, made, out[-300:]))
        ref = block(read(os.path.join(d, stem + "1.k"))) if made else []
    else:
        check("%s N-1 플래그 없음 — rc 1 · 덱을 쓰지 않는다(원래부터)" % tag, rc == 1 and not made, (rc, made, out[-300:]))
        ref = []
    if ref_block_from is not None:
        ref = ref_block_from(d)
    check("%s 기준 목록(덱 머리 블록)이 비지 않았다" % tag, bool(ref), ref)
    # N-2 플래그 · N-3 YAML
    for label, yaml_extra, args in (("N-2 ★--strict-no-write", "", ("--strict-no-write",)),
                                    ("N-3 ★strict_no_write: true", "strict_no_write: true\n", ())):
        out_stem = stem + ("2" if args else "3")
        write(os.path.join(d, out_stem + ".yaml"), yaml_of(yaml_extra, out_stem))
        for ext in (".k", ".dynain"):
            write(os.path.join(d, out_stem + ext), SENTINEL)   # 이미 있던 산출 — 그대로 남아야 한다
        rc, out = run(binary, d, cmd, out_stem + ".yaml", *args)
        kept = all(read(os.path.join(d, out_stem + ext)) == SENTINEL for ext in (".k", ".dynain"))
        newfiles = [f for f in outputs(d, out_stem) if f not in (out_stem + ".k", out_stem + ".dynain")]
        check("%s %s — rc 1 · 아무 산출도 쓰지 않았다(이미 있던 산출 그대로 · 새 파일 없음)" % (tag, label),
              rc == 1 and kept and not newfiles, (rc, kept, newfiles, out[-300:]))
        got = block(out, tags)
        check("%s %s — 콘솔 목록이 덱 머리 블록과 같다(%d 줄)" % (tag, label, len(ref)), got == ref,
              (len(got), len(ref), [x for x in got if x not in ref][:2], [x for x in ref if x not in got][:2]))
        ll = last_line(out)
        check("%s %s — 마지막 줄이 [ERROR] 로 쓰지 않았다고 말한다" % (tag, label),
              ll.startswith("[ERROR]") and ("--strict-no-write" in ll or "쓰지 않았" in ll), ll)
    # N-4 warn
    write(os.path.join(d, "n4.yaml"), yaml_of("strict_no_write: true\n", stem + "4", warn=True))
    rc, out = run(binary, d, cmd, "n4.yaml", "--strict-no-write")
    check("%s N-4 pid_refs: warn + 플래그 — rc 0 · 덱 씀(warn 은 그대로)" % tag,
          rc == 0 and os.path.exists(os.path.join(d, stem + "4.k")), (rc, out[-300:]))
    # N-6 bool
    write(os.path.join(d, "n6.yaml"), yaml_of("strict_no_write: maybe\n", stem + "6"))
    rc, out = run(binary, d, cmd, "n6.yaml")
    check("%s N-6 strict_no_write: maybe — rc 1 · 덱 없음" % tag,
          rc == 1 and "strict_no_write" in out and not outputs(d, stem + "6"), (rc, out[-300:]))
    return d


def clean_case(binary, root, tag, prepare, cmd, yaml_of, stem):
    """N-5 — 못 옮긴 자리가 없는 덱: 플래그가 있어도 rc 0 · 같은 산출."""
    d = os.path.join(root, tag + "_clean")
    os.makedirs(d)
    prepare(d)
    write(os.path.join(d, "a.yaml"), yaml_of("", stem + "a"))
    write(os.path.join(d, "b.yaml"), yaml_of("strict_no_write: true\n", stem + "b"))
    rca, outa = run(binary, d, cmd, "a.yaml")
    rcb, outb = run(binary, d, cmd, "b.yaml", "--strict-no-write")
    # 산출 이름(곁 파일 *INCLUDE 의 이름)만 다르다 — a 를 b 로 바꿔 견준다
    same = rca == 0 and rcb == 0 and \
        [l.replace(stem + "a", stem + "b") for l in read(os.path.join(d, stem + "a.k")).splitlines() if not l.startswith("$ ")] == \
        [l for l in read(os.path.join(d, stem + "b.k")).splitlines() if not l.startswith("$ ")]
    check("%s N-5 못 옮긴 자리가 없으면 플래그가 있어도 rc 0 · 같은 덱" % tag, same, (rca, rcb, outb[-300:]))


def side_files(binary, root):
    """S-1 — warpage 진단 셋 · battery 덱(처리 루프가 덱보다 먼저 쓰는 곁 파일) 뒤에 restack 이 못 옮긴 자리를 남긴다."""
    print("[S-1 assemble 곁 파일 — --strict-no-write 로 멈추면 이 실행이 쓴 것만 지운다]")
    d = os.path.join(root, "side")
    os.makedirs(d)
    write(os.path.join(d, "box.yaml"), BOX)
    run(binary, d, "generate", "box", "box.yaml")
    write(os.path.join(d, "m.k"), read(os.path.join(d, "box.k")).replace("*END", REF_CARDS + "*END", 1))
    write(os.path.join(d, "w.dat"), "0 0 0 0 0\n0 50 100 50 0\n0 0 0 0 0\n")
    bat = read(os.path.join(REPO, "examples", "battery", "swell", "stacked", "stacked_swell.yaml"))
    bat = "\n".join("output: bt" if l.startswith("output:") else "tier: -1" if l.startswith("tier:") else l for l in bat.splitlines())
    write(os.path.join(d, "bat.yaml"), bat + "\n")
    layers = RESTACK_YAML.split("layers:\n", 1)[1]

    def yaml(out, prefix):
        return ("base_model: m.k\noutput: %s\noperations:\n  - type: warpage\n    target_pid: 1\n    dat_file: w.dat\n    plane: xy\n"
                "    deflection_axis: +z\n    unit: um\n    mode: deform\n    debug: true\n    debug_prefix: %s\n"
                "  - type: battery\n    config: bat.yaml\n  - type: restack\n    target_pid: 1\n    direction: z\n    layers:\n%s"
                "material:\n  E: 210000.0\n  nu: 0.3\n"
                % (out, prefix, "".join("    " + l + "\n" for l in layers.rstrip("\n").split("\n"))))
    deck = os.path.join(d, "bt_tier-1_phase1.k")
    dbg = [os.path.join(d, "dbg", "warp" + x) for x in ("_raw.dat", "_curvature.dat", "_warpage.vtk")]
    # 플래그 없음 — 곁 파일은 남고 덱도 쓴다(rc 1 · 오늘과 같다)
    write(os.path.join(d, "s0.yaml"), yaml("s0", "dbg/warp"))
    rc, out = run(binary, d, "assemble", "s0.yaml")
    check("S-1 플래그 없음 — rc 1 · 덱 · 진단 셋 · battery 덱이 다 있다(오늘과 같다)",
          rc == 1 and os.path.exists(os.path.join(d, "s0.k")) and os.path.exists(deck) and all(os.path.exists(f) for f in dbg),
          (rc, out[-300:]))
    shutil.rmtree(os.path.join(d, "dbg"))
    os.remove(deck)
    # ★플래그 — 이 실행이 쓴 넷(셋 + battery 덱)과 만든 폴더 dbg/ 를 지운다
    write(os.path.join(d, "s1.yaml"), yaml("s1", "dbg/warp"))
    rc, out = run(binary, d, "assemble", "s1.yaml", "--strict-no-write")
    gone = not os.path.exists(deck) and not os.path.exists(os.path.join(d, "dbg"))
    # 목록은 이 실행이 쓴 그 경로 그대로다 — 여기선 YAML 이 작업 폴더에 있어 상대 이름
    rel = ["dbg/warp_raw.dat", "dbg/warp_curvature.dat", "dbg/warp_warpage.vtk", "bt_tier-1_phase1.k", "dbg/"]
    listed = all(("  지움: " + f + "\n") in out for f in rel)
    check("★S-1 --strict-no-write — rc 1 · 덱 없음 · 진단 셋 셋 · battery 덱 · 만든 폴더 dbg/ 가 지워졌다(예전엔 남았다)",
          rc == 1 and not os.path.exists(os.path.join(d, "s1.k")) and gone, (rc, os.listdir(d), out[-400:]))
    check("S-1 --strict-no-write — 「이 실행이 앞서 쓴 곁 파일 5 개를 지웠다」 · 「지움: <경로>」 다섯 줄",
          "곁 파일 5 개를 지웠다" in out and listed, out[-700:])
    ll = last_line(out)
    check("S-1 --strict-no-write — 마지막 줄은 그대로 [ERROR](플래그를 말한다)", ll.startswith("[ERROR]") and "--strict-no-write" in ll, ll)
    # 실행 전부터 있던 battery 덱 — 지우지 않는다(덮어쓴 채 「남김」)
    write(deck, SENTINEL)
    write(os.path.join(d, "s2.yaml"), yaml("s2", "dbg/warp"))
    rc, out = run(binary, d, "assemble", "s2.yaml", "--strict-no-write")
    check("★S-1 실행 전부터 있던 battery 덱 — 지우지 않는다 · 「남김: <경로>」 · 이 실행이 만든 진단 셋 · 폴더는 지운다",
          rc == 1 and os.path.exists(deck) and "  남김: bt_tier-1_phase1.k\n" in out and "지움: bt_tier-1_phase1.k" not in out
          and not os.path.exists(os.path.join(d, "dbg")) and "곁 파일 1 개는 지우지 않았다" in out, (rc, out[-500:]))


def failing_op(binary, root):
    """S-3 — 뒤 처리가 실패해 멈춰도 이 실행이 앞서 쓴 곁 파일을 지운다(δ4 탐침 snw_attack G)."""
    print("[S-3 restack(못 옮긴 자리) → battery → merge(pid_refs: warn · 없는 PID) 실패]")
    d = os.path.join(root, "failop")
    os.makedirs(d)
    write(os.path.join(d, "box.yaml"), BOX)
    run(binary, d, "generate", "box", "box.yaml")
    write(os.path.join(d, "m.k"), read(os.path.join(d, "box.k")).replace("*END", REF_CARDS + "*END", 1))
    bat = read(os.path.join(REPO, "examples", "battery", "swell", "stacked", "stacked_swell.yaml"))
    bat = "\n".join("output: bt" if l.startswith("output:") else "tier: -1" if l.startswith("tier:") else l for l in bat.splitlines())
    write(os.path.join(d, "bat.yaml"), bat + "\n")
    layers = RESTACK_YAML.split("layers:\n", 1)[1]
    write(os.path.join(d, "s.yaml"),
          "base_model: m.k\noutput: s\noperations:\n  - type: restack\n    target_pid: 1\n    direction: z\n    layers:\n%s"
          "  - type: battery\n    config: bat.yaml\n  - type: merge\n    pids: [77, 78]\n    name: H\n    direction: 2\n"
          "    pid_refs: warn\nmaterial:\n  E: 210000.0\n  nu: 0.3\n" % "".join("    " + l + "\n" for l in layers.rstrip("\n").split("\n")))
    deck = os.path.join(d, "bt_tier-1_phase1.k")
    # 플래그 없음 — 예전 그대로 battery 덱이 남는다(merge 실패 · rc 1)
    rc, out = run(binary, d, "assemble", "s.yaml")
    check("S-3 플래그 없음 — merge 실패 rc 1 · battery 덱은 남는다(예전 그대로)", rc == 1 and os.path.exists(deck), (rc, out[-300:]))
    os.remove(deck)
    rc, out = run(binary, d, "assemble", "s.yaml", "--strict-no-write")
    ll = last_line(out)
    check("★S-3 --strict-no-write — merge 실패 rc 1 · battery 덱을 지웠다 · 「지움: bt_tier-1_phase1.k」 · 덱 s.k 없음 · 마지막 줄 [ERROR]",
          rc == 1 and not os.path.exists(deck) and "  지움: bt_tier-1_phase1.k\n" in out and not os.path.exists(os.path.join(d, "s.k"))
          and ll.startswith("[ERROR]"), (rc, sorted(os.listdir(d)), out[-500:]))
    # 실행 전부터 있던 battery 덱 — 지우지 않는다(「남김」)
    write(deck, SENTINEL)
    rc, out = run(binary, d, "assemble", "s.yaml", "--strict-no-write")
    check("S-3 실행 전부터 있던 battery 덱 — 지우지 않는다 · 「남김: bt_tier-1_phase1.k」",
          rc == 1 and os.path.exists(deck) and "  남김: bt_tier-1_phase1.k\n" in out, (rc, out[-400:]))


def unknown_flags(binary, root):
    """N-7 — 모르는 플래그는 rc 1."""
    print("[N-7 모르는 플래그]")
    d = os.path.join(root, "flags")
    os.makedirs(d)
    write(os.path.join(d, "box.yaml"), BOX)
    run(binary, d, "generate", "box", "box.yaml")
    write(os.path.join(d, "m.k"), read(os.path.join(d, "box.k")).replace("*END", REF_CARDS + "*END", 1))
    write(os.path.join(d, "r.yaml"), RESTACK_YAML.format(model="m.k", out="o.k"))
    for cmd in ("assemble", "restack", "merge", "cnrb2spring"):
        for flag in ("--strict-nowrite", "-x"):
            before = sorted(os.listdir(d))
            rc, out = run(binary, d, cmd, "r.yaml", flag)
            check("★N-7 %s r.yaml %s — rc 1 · 「Unknown option: %s」 · 쓴 파일 없음" % (cmd, flag, flag),
                  rc == 1 and ("Unknown option: " + flag) in out and sorted(os.listdir(d)) == before, (rc, out[-300:]))


def item_key(binary, root):
    """N-8 — 항목 안의 맨 위 키."""
    print("[N-8 operations[] 항목 안의 strict_no_write]")
    d = os.path.join(root, "itemkey")
    os.makedirs(d)
    write(os.path.join(d, "box.yaml"), BOX)
    run(binary, d, "generate", "box", "box.yaml")
    write(os.path.join(d, "m.k"), read(os.path.join(d, "box.k")).replace("*END", REF_CARDS + "*END", 1))
    layers = RESTACK_YAML.split("layers:\n", 1)[1]
    write(os.path.join(d, "a.yaml"), "base_model: m.k\noutput: a\noperations:\n  - type: restack\n    target_pid: 1\n"
          "    strict_no_write: true\n    direction: z\n    layers:\n%smaterial:\n  E: 210000.0\n  nu: 0.3\n"
          % "".join("    " + l + "\n" for l in layers.rstrip("\n").split("\n")))
    rc, out = run(binary, d, "assemble", "a.yaml")
    check("★N-8 항목 안 strict_no_write — 경고 「맨 위 키 strict_no_write 는 operations[] 항목 안에서 읽지 않는다」 · 덱을 쓰고 rc 1",
          rc == 1 and "맨 위 키 strict_no_write 는 operations[] 항목 안에서 읽지 않는다" in out and os.path.exists(os.path.join(d, "a.k")),
          (rc, out[-400:]))
    # 사용자 결정 2026-12-04 「경고만」 — 다섯 키 모두 키마다 한 줄 · 글에 「맨 위로 옮겨라」 · rc 그대로(0) · 덱은 맨 위 키대로
    d = os.path.join(root, "itemkey5")
    os.makedirs(d)
    write(os.path.join(d, "box.yaml"), BOX)
    run(binary, d, "generate", "box", "box.yaml")
    keys = ["strict_no_write: true", "base_model: none.k", "dynamic_relaxation: true", "dynain_embed: true", "flatten_includes: true"]
    write(os.path.join(d, "a.yaml"), "base_model: box.k\noutput: a\noperations:\n  - type: restack\n    target_pid: 1\n%s"
          "    direction: z\n    layers:\n%smaterial:\n  E: 210000.0\n  nu: 0.3\n"
          % ("".join("    " + k + "\n" for k in keys), "".join("    " + l + "\n" for l in layers.rstrip("\n").split("\n"))))
    rc, out = run(binary, d, "assemble", "a.yaml")
    warns = [l for l in out.splitlines() if "맨 위 키" in l]
    every = all(sum(1 for l in warns if ("맨 위 키 %s 는" % k.split(":")[0]) in l) == 1 for k in keys)
    check("★N-8 다섯 키 — 키마다 경고 한 줄 · 글에 「맨 위로 옮겨라」 · rc 0 · 덱 a.k",
          rc == 0 and len(warns) == 5 and every and all("맨 위로 옮겨라" in l for l in warns) and os.path.exists(os.path.join(d, "a.k")),
          (rc, warns, out[-300:]))


def side_paths(binary, root):
    """S-2 — 끊긴 링크 · 같은 파일 두 이름."""
    print("[S-2 곁 파일 자리 — 끊긴 링크 · 두 이름]")
    layers = RESTACK_YAML.split("layers:\n", 1)[1]
    warp = ("  - type: warpage\n    target_pid: 1\n    dat_file: w.dat\n    plane: xy\n    deflection_axis: +z\n    unit: um\n"
            "    mode: deform\n    debug: true\n    debug_prefix: %s\n")
    rest = ("  - type: restack\n    target_pid: 1\n    direction: z\n    layers:\n%smaterial:\n  E: 210000.0\n  nu: 0.3\n"
            % "".join("    " + l + "\n" for l in layers.rstrip("\n").split("\n")))

    def stage(tag, prefixes):
        d = os.path.join(root, "s2_" + tag)
        os.makedirs(d)
        write(os.path.join(d, "box.yaml"), BOX)
        run(binary, d, "generate", "box", "box.yaml")
        write(os.path.join(d, "m.k"), read(os.path.join(d, "box.k")).replace("*END", REF_CARDS + "*END", 1))
        write(os.path.join(d, "w.dat"), "0 0 0 0 0\n0 50 100 50 0\n0 0 0 0 0\n")
        write(os.path.join(d, "s.yaml"), "base_model: m.k\noutput: s\noperations:\n" + "".join(warp % p for p in prefixes) + rest)
        return d

    def tree(d):
        out = []
        for r, ds, fs in os.walk(d):
            for n in ds + fs:
                p = os.path.join(r, n)
                out.append(os.path.relpath(p, d) + (" -> " + os.readlink(p) if os.path.islink(p) else ""))
        return sorted(out)

    d = stage("link", ["dx"])
    os.symlink("target_nowhere.dat", os.path.join(d, "dx_raw.dat"))
    before = tree(d)
    rc, out = run(binary, d, "assemble", "s.yaml", "--strict-no-write")
    check("★S-2 끊긴 링크 자리 — 링크는 남기고(「남김: dx_raw.dat」) 그 링크로 만든 target_nowhere.dat 는 지운다 · 폴더가 실행 전과 같다",
          rc == 1 and tree(d) == before and "  남김: dx_raw.dat\n" in out and "target_nowhere.dat\n" in out and
          os.path.islink(os.path.join(d, "dx_raw.dat")) and not os.path.exists(os.path.join(d, "target_nowhere.dat")),
          (rc, sorted(set(tree(d)) ^ set(before)), out[-500:]))
    d = stage("alias", ["dw/x", "./dw/x"])
    rc, out = run(binary, d, "assemble", "s.yaml", "--strict-no-write")
    check("★S-2 같은 셋을 dw/x · ./dw/x 로 — 하나로 보아 다 지운다(dw/ 도) · 「남김」 없음",
          rc == 1 and not os.path.exists(os.path.join(d, "dw")) and "남김" not in out, (rc, tree(d), out[-500:]))
    d = stage("alias_pre", ["./dw/x", "dw/x"])
    os.makedirs(os.path.join(d, "dw"))
    for sfx in ("_raw.dat", "_curvature.dat", "_warpage.vtk"):
        write(os.path.join(d, "dw", "x" + sfx), "PRE\n")
    rc, out = run(binary, d, "assemble", "s.yaml", "--strict-no-write")
    check("S-2 실행 전부터 있던 셋을 두 이름으로 — 셋 다 남긴다 · 「지움」 없음",
          rc == 1 and all(os.path.exists(os.path.join(d, "dw", "x" + x)) for x in ("_raw.dat", "_curvature.dat", "_warpage.vtk"))
          and "지움" not in out, (rc, tree(d), out[-400:]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="snw_")
    try:
        def box(d, cards=REF_CARDS):
            write(os.path.join(d, "box.yaml"), BOX)
            run(binary, d, "generate", "box", "box.yaml")
            txt = read(os.path.join(d, "box.k"))
            write(os.path.join(d, "m.k"), txt.replace("*END", cards + "*END", 1) if cards else txt)

        # ── restack(단독) ──
        def rs_yaml(extra, out, warn=False):
            return RESTACK_YAML.format(model="m.k", out=out + ".k") + extra + ("pid_refs: warn\n" if warn else "")
        case(binary, root, "restack", box, "restack", rs_yaml, "rs")
        clean_case(binary, root, "restack", lambda d: box(d, ""), "restack", rs_yaml, "rs")

        # ── merge(단독) — 세 층 덱 + *CONSTRAINED_RIGID_BODIES 1 2(합치면 자기 자신을 가리킨다 — 못 옮긴다) ──
        three = read(os.path.join(REPO, "examples", "merge", "three_layer.k"))
        crb = "*CONSTRAINED_RIGID_BODIES\n$#    pidl      pidc\n         1         2\n"

        def mg_prep(d, cards=crb):
            write(os.path.join(d, "m.k"), three.replace("*END", cards + "*END") if cards else three)

        def mg_yaml(extra, out, warn=False):
            return ('model: m.k\noutput: %s.k\ndirection: z\nmethod: vrh\n%s%smerge:\n  - pids: [1, 2]\n    name: "Homog"\n'
                    % (out, extra, "pid_refs: warn\n" if warn else ""))
        case(binary, root, "merge", mg_prep, "merge", mg_yaml, "mg")
        clean_case(binary, root, "merge", lambda d: mg_prep(d, ""), "merge", mg_yaml, "mg")

        # ── assemble — restack 뒤에 다른 파트의 squeeze(→ .dynain) ──
        def as_yaml(extra, out, warn=False):
            layers = RESTACK_YAML.split("layers:\n", 1)[1]
            return ("base_model: m.k\noutput: %s\n%soperations:\n  - type: restack\n    target_pid: 1\n    direction: z\n%s    layers:\n%s"
                    "  - type: squeeze\n    target_pid: 2\n    eps_z: -0.01\n"
                    "material:\n  E: 210000.0\n  nu: 0.3\n"
                    % (out, extra, "    pid_refs: warn\n" if warn else "",
                       "".join("    " + l + "\n" for l in layers.rstrip("\n").split("\n"))))
        d = case(binary, root, "assemble", box, "assemble", as_yaml, "as")
        check("assemble 기준 — 플래그 없으면 .dynain 도 쓴다(그래서 N-2 · N-3 이 dynain 도 안 쓰는지 본다)",
              os.path.exists(os.path.join(d, "as1.dynain")), sorted(os.listdir(d)))
        clean_case(binary, root, "assemble", lambda d: box(d, ""), "assemble", as_yaml, "as")

        # ── assemble 안의 merge ──
        def am_yaml(extra, out, warn=False):
            return ("base_model: m.k\noutput: %s\n%soperations:\n  - type: merge\n    pids: [1, 2]\n    name: Homog\n"
                    "    direction: 2\n%s" % (out, extra, "    pid_refs: warn\n" if warn else ""))
        case(binary, root, "assemble_merge", mg_prep, "assemble", am_yaml, "am")

        # ── cnrb2spring — 원래부터 덱을 쓰지 않는다 · 플래그는 목록(PIDREF · SETREF)을 콘솔로 다 낸다 ──
        ref = ("*DATABASE_HISTORY_PART\n      1201\n"
               "*BOUNDARY_SPC_SET\n      9001         0         1         1         1         1         1         1")

        def cs_prep(d):
            write(os.path.join(d, "m.k"), shell_deck(extra_cards=ref))

        def cs_yaml(extra, out, warn=False):
            return "model: m.k\noutput: %s.k\naxis: z\n%s%s" % (out, extra, "pid_refs: warn\n" if warn else "")

        def cs_ref(d):   # warn 이면 덱을 쓰고 머리에 두 블록이 실린다 — 그것이 기준 목록이다
            write(os.path.join(d, "w.yaml"), cs_yaml("", "csw", warn=True))
            run(binary, d, "cnrb2spring", "w.yaml")
            p = os.path.join(d, "csw.k")
            return block(read(p), ("$ KOOREMAPPER-PIDREF", "$ KOOREMAPPER-SETREF")) if os.path.exists(p) else []
        case(binary, root, "cnrb2spring", cs_prep, "cnrb2spring", cs_yaml, "cs",
             tags=("$ KOOREMAPPER-PIDREF", "$ KOOREMAPPER-SETREF"), writes_without_flag=False, ref_block_from=cs_ref)
        side_files(binary, root)
        side_paths(binary, root)
        failing_op(binary, root)
        unknown_flags(binary, root)
        item_key(binary, root)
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
