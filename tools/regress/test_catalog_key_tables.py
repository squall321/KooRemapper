#!/usr/bin/env python3
# 바이너리의 D12 아는 키 표에 있는 키가 카탈로그 키 표에 다 있는지 · 카탈로그 예제 65 가 편집기 키 나무에서 경고 0 인지 보는 회귀 시험
"""카탈로그 키 표 ↔ 바이너리 아는 키 표 (2026-12-04 사용자 결정 「채우고 바이너리와 대조 시험」).

왜 이 시험이 있나.

  카탈로그(platform/core/kooremapper_core/catalog_data.json — 손으로 적는 JSON)의 키 표는 콘솔 op 편집기(키 고르기 · 모르는 키 경고)와
  MCP describe_operation 이 읽는다. 바이너리가 읽는 키가 표에 빠져 있으면 편집기는 그 키를 「모르는 키」 로 잘못 알리고(낱 op 예제
  스물넷이 그랬다 — assemble 꼴로 적은 base_model · output · operations …) 고르기 목록에도 없다. 2026-12-04 판에서 바이너리 표에 있는데
  카탈로그에 없던 키가 148(잎 이름) — 낱 op 열셋의 공통 머리 · assemble operations[] 항목 서른일곱 · meshfix 구역 · matswap 맨 위 …
  이었다. 채운 뒤로 새 키를 바이너리 표에만 더하면 여기서 빨개진다.

무엇을 보나.
  K-1  소스의 D12 표(catalog_key_tables.binary_key_tables — 꼴은 그 머리말)가 op 마흔하나에서 읽힌다 · 표의 op 이름이 모두 카탈로그
       op 이다 · 카탈로그 op 예순다섯이 「표 있음」 · 「표 없음 열넷(NO_TABLE_OPS — 손으로 채운다)」 · 「YAML 없음 열(NON_YAML_OPS)」
       가운데 꼭 하나에 든다(새 op 이 어디에도 없으면 빨갛다 — 목록을 고쳐라)
  K-2  ★op 마다 바이너리 표의 키가 카탈로그 키 표(keys[].path · 구조 설정 인자의 params[].yaml_path)의 마디 이름 가운데 있다 —
       표들은 들여쓰기 · 자리와 무관하게 키 글자를 견주므로 잎 이름으로 잰다
  K-3  변이 — 카탈로그 사본에서 키 하나를 지우면 K-2 가 그 키를 짚는다(이 시험이 빈 비교로 초록이 되지 않게)
  K-4  ★카탈로그 예제 65 를 편집기 키 나무(콘솔 opeditor schema.ts · yamlLint.ts 의 규칙을 옮긴 것)로 견주면 모르는 키 0
  K-5  바이너리로 대조 — 단독 op 열셋은 standaloneKeys 표(공통 머리 + op 키 — 하위 구역 표는 빼고)의 키를 모두 맨 위에 적은 설정을
       바이너리에 주면 「모르는 키」 줄이 하나도 없다(정적 추출이 바이너리와 같은 표를 읽었다)

usage: test_catalog_key_tables.py <KooRemapper 바이너리>
"""
import copy
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import catalog_key_tables as ckt  # noqa: E402

FAILS, OKS = [], []
STANDALONE = ("wrap", "update", "restack", "bend", "indent", "formstrain", "convert", "refine", "elform", "disconnect", "iga",
              "warpage", "offset")


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def missing_keys(tables, cat):
    return {op: sorted(keys - ckt.catalog_leaves(cat[op])) for op, keys in tables.items()
            if op in cat and keys - ckt.catalog_leaves(cat[op])}


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    tables = ckt.binary_key_tables()
    cat = ckt.load_catalog()

    print("[K-1 표 읽기 · op 나눔]")
    check("K-1 D12 표를 op %d 개에서 읽었다(2026-12-04 판 41)" % len(tables), len(tables) >= 41, sorted(tables))
    check("K-1 빈 표가 없다", all(tables.values()), [op for op, k in tables.items() if not k])
    check("K-1 표의 op 이름이 모두 카탈로그 op 이다", set(tables) <= set(cat), sorted(set(tables) - set(cat)))
    groups = {op: [g for g, s in (("표", set(tables)), ("표 없음", set(ckt.NO_TABLE_OPS)), ("YAML 없음", set(ckt.NON_YAML_OPS)))
                   if op in s] for op in cat}
    check("K-1 카탈로그 op %d 개가 「표 · 표 없음 · YAML 없음」 가운데 꼭 하나에 든다" % len(cat),
          all(len(g) == 1 for g in groups.values()), {op: g for op, g in groups.items() if len(g) != 1})

    print("[K-2 바이너리 표의 키 ⊂ 카탈로그 키 표]")
    miss = missing_keys(tables, cat)
    for op in sorted(tables):
        if op in cat:
            check("K-2 %s — 바이너리 키 %d 개가 카탈로그에 있다" % (op, len(tables[op])), op not in miss, miss.get(op))

    print("[K-3 변이 — 카탈로그 사본에서 키 하나를 지우면 짚는다]")
    # 그 op 의 다른 자리에 같은 잎 이름이 없는 키를 고른다(있으면 지워도 잎으로는 남는다)
    for op, path in (("assemble", "operations[].radius_scale"), ("bend", "base_model"), ("cnrb2spring", "eps"),
                     ("tetremesh", "iterate.keep_best")):
        cut = copy.deepcopy(cat)
        before = len(cut[op]["keys"])
        cut[op]["keys"] = [k for k in cut[op]["keys"] if k["path"] != path]
        leaf = path.split(".")[-1]
        m = missing_keys({op: tables[op]}, cut)
        check("K-3 %s 의 %s 를 지우면 K-2 가 「%s」 를 짚는다" % (op, path, leaf),
              len(cut[op]["keys"]) == before - 1 and m.get(op) == [leaf], m.get(op))

    print("[K-4 카탈로그 예제를 편집기 키 나무로 — 모르는 키 0]")
    bad = {name: ckt.example_unknown_keys(o) for name, o in cat.items()}
    bad = {n: u for n, u in bad.items() if u}
    check("K-4 예제 %d 개 — 편집기 모르는 키 0" % len(cat), not bad, bad)

    print("[K-5 바이너리로 대조 — 단독 op 열셋은 표의 키를 다 적어도 「모르는 키」 0 줄]")
    stand = ckt.standalone_tables()
    check("K-5 standaloneKeys 표를 단독 op 열셋에서 읽었다", set(stand) == set(STANDALONE), sorted(stand))
    root = tempfile.mkdtemp(prefix="catalog_keys_")
    try:
        for op in sorted(stand):
            d = os.path.join(root, op)
            os.makedirs(d)
            # 키마다 한 줄 「키: 0」 — 이 파서는 들여쓰기와 무관하게 줄마다 키를 재므로 맨 위에 늘어놓아도 표 전체를 잰다(덱이 없어
            # 경고 뒤 rc 1 로 멈춘다). 값으로 멈추는 키(dynain_embed · flatten_includes · target_pid(s) …)는 참거짓 · 수로 준다
            lines = []
            for k in sorted(stand[op]):
                v = {"dynain_embed": "false", "flatten_includes": "false", "target_pids": "[1]", "target_pid": "1"}.get(k, "0")
                lines.append("%s: %s" % (k, v))
            open(os.path.join(d, "c.yaml"), "w").write("\n".join(lines) + "\n")
            p = subprocess.run([binary, op, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=120,
                               encoding="utf-8", errors="replace")
            out = p.stdout + p.stderr
            unknown = [l.strip() for l in out.splitlines() if "모르는 키" in l]
            check("K-5 %s — 표의 키 %d 개를 다 적은 설정에 「모르는 키」 0 줄" % (op, len(stand[op])), not unknown, unknown[:4])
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
