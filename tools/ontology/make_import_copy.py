# 온톨로지 정본에서 SP 가져오기용 사본(맨 위 `_` 칸을 뺀 *.import.json)을 만든다 — --check 는 다시 만든 결과가 커밋본과 다르면 종료 코드 1
"""
사용: python3 tools/ontology/make_import_copy.py          → platform/core/ontology/<이름>.import.json 갱신
      python3 tools/ontology/make_import_copy.py --check  → 다시 만든 결과가 커밋본과 다르면 종료 코드 1

SP 허브의 정의 가져오기는 맨 위에 모르는 칸(`_note` · `_version` …)이 있으면 파일째 거절한다(`importer._reject_unknown`). 정본 해석 어휘
`dynaforge-cae.json` 은 생산 쪽과 바이트 사본이라 그 칸을 싣는다 — 허브에 넣을 때는 사본을 쓴다. 사본은 맨 위 칸이 `_` 로 시작하는 정본마다
하나이고, 그 칸만 빼 정본과 같은 꼴(들여쓰기 2 · 글자 그대로 · 끝 줄바꿈 하나)로 적는다. JSON 에는 주석이 없고 맨 위 칸을 더하면 다시
거절되므로 사본에는 머리말을 달지 않는다(이 스크립트 · 계획 문서가 말한다).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ONTOLOGY = os.path.join(ROOT, "platform", "core", "ontology")
SUFFIX = ".import.json"


def dump(doc):
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


def canonicals():
    """사본을 낼 정본 — 이 폴더(history 밖)의 *.json 가운데 사본이 아니고 맨 위에 `_` 칸이 있는 것."""
    out = []
    for name in sorted(os.listdir(ONTOLOGY)):
        if not name.endswith(".json") or name.endswith(SUFFIX):
            continue
        with open(os.path.join(ONTOLOGY, name), encoding="utf-8") as f:
            doc = json.load(f)
        if any(k.startswith("_") for k in doc):
            out.append(name)
    return out


def render():
    """사본 이름 → 글. 정본이 이 꼴(`dump`)로 적혀 있지 않으면 멈춘다 — 「정본과 같은 꼴」 이 거짓이 된다."""
    out = {}
    for name in canonicals():
        with open(os.path.join(ONTOLOGY, name), encoding="utf-8") as f:
            raw = f.read()
        doc = json.loads(raw)
        if dump(doc) != raw:
            raise SystemExit(f"{name} 이 들여쓰기 2 · 글자 그대로의 꼴이 아니다 — 사본을 같은 꼴로 적을 수 없다")
        out[name[:-len(".json")] + SUFFIX] = dump({k: v for k, v in doc.items() if not k.startswith("_")})
    return out


def main():
    want = render()
    have = sorted(n for n in os.listdir(ONTOLOGY) if n.endswith(SUFFIX))
    if "--check" in sys.argv:
        bad = sorted(n for n in want if not os.path.exists(os.path.join(ONTOLOGY, n))
                     or open(os.path.join(ONTOLOGY, n), encoding="utf-8").read() != want[n])
        stray = sorted(set(have) - set(want))
        if bad or stray:
            print(f"가져오기 사본이 정본과 다르다 {bad} · 정본 없는 사본 {stray} — make_import_copy.py 를 다시 돌릴 것")
            sys.exit(1)
        print(f"가져오기 사본 최신 {sorted(want)}")
        return
    for name, text in want.items():
        with open(os.path.join(ONTOLOGY, name), "w", encoding="utf-8") as f:
            f.write(text)
    for name in sorted(set(have) - set(want)):
        os.remove(os.path.join(ONTOLOGY, name))
    print(f"생성: {sorted(want)}" + (f" · 지움 {sorted(set(have) - set(want))}" if set(have) - set(want) else ""))


if __name__ == "__main__":
    main()
