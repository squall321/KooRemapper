# 업로드 메타 meta.includes 가 바이너리의 인클루드 닫힘(modelmeta include_closure)에서 오고, 없으면 훑기로 되돌아가는지 보는 시험
"""`meta.includes` 의 정본 하나 — modelmeta 닫힘 칸 · 되돌림 길 · 1열 규칙 훑기 (2026-12-12 · 사용자 결정 Q4).

왜 이 시험이 있나.

  업로드 메타의 `meta.includes` 는 Python 훑기가 댔다 — 카드마다 **첫 이름 하나**만 읽고(한 카드의 둘째 이름을 못 봤다),
  ` +` 이음을 몰라 반쪽 이름을 실었고, 중첩 인클루드를 안 보았으며, 덱의 `*END` 뒤 카드와 들여 쓴 `  *INCLUDE`(앞 블록의
  데이터)까지 셌다. 같은 덱을 바이너리는 정본 닫힘(LS-DYNA 규칙)으로 읽으므로 화면 · 관문(`include_status` · `dangling_status` ·
  `_reinspect_includers`)이 보는 인클루드와 잡이 읽는 인클루드가 갈렸다. 결정 Q4 — 「업로드 때 이미 도는 modelmeta JSON 에 닫힘
  칸(쓴 이름 · 찾음/못 찾음 · 따라가지 않은 것)을 더하고 meta.includes 를 그 값으로 채운다 — 정본 하나. Python 훑기는 개행 ·
  키워드 셈 · 파트 제목만 남기고 1열 규칙으로 맞춘다.」

무엇을 보나.
  1 바이너리 규칙 사례(이름 여러 장 · ` +` 이음 · 파일마다 첫 `*END` · 들여 쓴 줄 · `*INCLUDE_PATH` · 못 찾음 · `_TRANSFORM`)에서
    `meta.includes` = 닫힘 이름(적힌 그대로 · 읽은 차례) · 찾음/까닭 · 따라가지 않은 카드 — 옛 바이너리면 건너뛴다
  2 되돌림 — modelmeta 가 실패하거나({error} · 예외) 칸이 없으면(옛 바이너리 · 꼴이 어긋남) 훑기 이름 · `includes_source: scan`
  3 `run_modelmeta` 가 JSON 의 `model.include_closure` 를 넘긴다(옛 JSON 이면 None)
  4 훑기의 1열 규칙 — 들여 쓴 `*` 줄은 키워드 셈 · 파트 제목 · 이름에 들지 않고, 키워드 줄은 이름이 아니다
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.runner import kfile_inspect as ki  # noqa: E402
from app.runner import kfile_modelmeta as km  # noqa: E402

_MESH = ("*NODE\n"
         "       1             0.0             0.0             0.0\n"
         "       2             1.0             0.0             0.0\n"
         "       3             1.0             1.0             0.0\n"
         "       4             0.0             1.0             0.0\n"
         "*ELEMENT_SHELL\n"
         "       1       1       1       2       3       4\n"
         "*PART\np1\n         1         1         1\n"
         "*SECTION_SHELL\n         1         2\n       1.0       1.0       1.0       1.0\n"
         "*MAT_ELASTIC\n         1  7.85E-09    210000       0.3\n")
_EMPTY = "*KEYWORD\n*END\n"


def _rule_deck(d: Path) -> Path:
    """바이너리 규칙 사례 — 주 덱과 끌어온 파일들. `afterend.k` · `after_a_end.k` · `indented.k` 는 LS-DYNA 가 읽지 않는 이름이다."""
    main = d / "main.k"
    main.write_text(
        "*KEYWORD\n"
        "*INCLUDE_PATH\nincdir\n"
        "*INCLUDE\na.k\nb.k\n"                      # 한 카드에 이름 둘
        "*INCLUDE\nlong_name_part1 +\n_part2.k\n"   # ` +` 이음
        "*COMMENT\n  *INCLUDE\nindented.k\n"        # 들여 쓴 `*` 줄은 *COMMENT 의 글이다
        "*INCLUDE_TRANSFORM\nt.k\n         0         0         0         0         0         0         0         0\n"
        "*INCLUDE\nmissing.k\n"
        "*INCLUDE\ninpath.k\n"                      # `*INCLUDE_PATH` 폴더에서 찾는다
        + _MESH + "*END\n*INCLUDE\nafterend.k\n", newline="\n")
    (d / "a.k").write_text("*KEYWORD\n*INCLUDE\nnested.k\n*END\n*INCLUDE\nafter_a_end.k\n", newline="\n")
    for name in ("b.k", "nested.k", "t.k", "long_name_part1_part2.k", "afterend.k", "after_a_end.k", "indented.k"):
        (d / name).write_text(_EMPTY, newline="\n")
    (d / "incdir").mkdir()
    (d / "incdir" / "inpath.k").write_text(_EMPTY, newline="\n")
    return main


@pytest.mark.skipif(not settings.kooremapper_bin.exists(), reason="KooRemapper 바이너리 없음")
def test_includes_come_from_the_binary_closure(tmp_path):
    main = _rule_deck(tmp_path)
    meta = ki.inspect_kfile(main)
    closure = (meta.get("modelmeta") or {}).get("include_closure")
    if closure is None:
        pytest.skip("옛 바이너리 — modelmeta 가 include_closure 칸을 내지 않는다(되돌림 길은 아래 시험이 본다)")
    expect = ["a.k", "nested.k", "b.k", "long_name_part1_part2.k", "missing.k", "inpath.k"]
    assert meta["includes"] == expect, meta["includes"]
    assert meta["includes_source"] == "modelmeta"
    assert [n["name"] for n in closure["names"]] == expect
    by = {n["name"]: n for n in closure["names"]}
    assert by["nested.k"]["file"] == "a.k" and by["a.k"]["file"] == "" and by["nested.k"]["line"] == 3, by["nested.k"]
    assert by["missing.k"]["found"] is False and by["missing.k"]["what"] == "unresolved" and by["missing.k"]["why"] == "없다"
    assert all(by[n]["found"] is True and by[n]["what"] == "followed" and by[n]["why"] is None for n in expect if n != "missing.k")
    assert closure["not_followed"] == [{"keyword": "*INCLUDE_TRANSFORM", "name": "t.k", "file": "", "line": 13}], closure
    assert closure["complete"] is False and closure["depth_cut"] is False
    # 같은 덱의 훑기(되돌림 값)는 규칙 사례마다 어긋난다 — 정본을 바이너리 하나로 둔 까닭
    assert ki._scan_keywords(main)["includes"] == ["a.k", "long_name_part1 +", "missing.k", "inpath.k", "afterend.k"]


def _fake_info(args, *, cwd=None, decks=(), timeout=None):
    return SimpleNamespace(exit_code=0, stdout="", stderr="")


_TWO = "*KEYWORD\n*INCLUDE\na.k\nb.k\n*END\n"   # 훑기는 첫 이름 a.k 만, 닫힘은 a.k · b.k


def _inspect_with(tmp_path, monkeypatch, mm):
    deck = tmp_path / "m.k"
    deck.write_text(_TWO, newline="\n")
    monkeypatch.setattr(ki, "run_kooremapper", _fake_info)
    monkeypatch.setattr(ki, "run_modelmeta", mm)
    return ki.inspect_kfile(deck)


def _closure(*names):
    return {"complete": True, "depth_cut": False, "not_followed": [],
            "names": [{"name": n, "file": "", "line": 3, "found": True, "what": "followed", "why": None} for n in names]}


def test_closure_names_fill_includes(tmp_path, monkeypatch):
    meta = _inspect_with(tmp_path, monkeypatch, lambda p, detect=False: {"parts": [], "include_closure": _closure("a.k", "b.k")})
    assert meta["includes"] == ["a.k", "b.k"] and meta["includes_source"] == "modelmeta", meta


@pytest.mark.parametrize("label, mm", [
    ("modelmeta 실패", lambda p, detect=False: {"error": "modelmeta produced no output"}),
    ("옛 바이너리(칸 없음)", lambda p, detect=False: {"parts": [], "include_closure": None}),
    ("꼴이 어긋남", lambda p, detect=False: {"parts": [], "include_closure": {"names": "a.k"}}),
    ("이름 없는 항목", lambda p, detect=False: {"parts": [], "include_closure": {"names": [{"file": ""}]}}),
])
def test_falls_back_to_the_scan(tmp_path, monkeypatch, label, mm):
    meta = _inspect_with(tmp_path, monkeypatch, mm)
    assert meta["includes"] == ["a.k"] and meta["includes_source"] == "scan", (label, meta)


def test_falls_back_when_modelmeta_raises(tmp_path, monkeypatch):
    def boom(p, detect=False):
        raise RuntimeError("binary crashed")
    meta = _inspect_with(tmp_path, monkeypatch, boom)
    assert meta["modelmeta"] == {"error": "binary crashed"}
    assert meta["includes"] == ["a.k"] and meta["includes_source"] == "scan", meta


def _fake_mm_writing(payload):
    def fake(args, *, cwd=None, decks=(), timeout=None):
        (Path(cwd) / ".mm_d_modelmeta.json").write_text(json.dumps(payload))
        return SimpleNamespace(exit_code=0, stdout="", stderr="", timed_out=False)
    return fake


def test_run_modelmeta_passes_the_closure_through(tmp_path, monkeypatch):
    deck = tmp_path / "d.k"
    deck.write_text(_EMPTY)
    c = _closure("a.k")
    monkeypatch.setattr(km, "run_kooremapper", _fake_mm_writing({"model": {"include_closure": c}, "parts": []}))
    assert km.run_modelmeta(deck)["include_closure"] == c
    monkeypatch.setattr(km, "run_kooremapper", _fake_mm_writing({"model": {}, "parts": []}))
    assert km.run_modelmeta(deck)["include_closure"] is None


def test_scan_follows_the_column_one_rule(tmp_path):
    deck = tmp_path / "c.k"
    deck.write_text(
        "*KEYWORD\n"
        "*COMMENT\n  *PART\n  indented title\n  *INCLUDE\n  ind.k\n"
        "*PART\nreal title\n         1         1         1\n"
        "*PART\n  *star title\n         2         1         1\n"   # 들여 쓴 `*` 줄은 데이터 — 제목이다
        "*INCLUDE\n*NODE\n       1             0.0             0.0             0.0\n"
        "*END\n", newline="\n")
    r = ki._scan_keywords(deck)
    assert r["keyword_counts"] == {"*KEYWORD": 1, "*COMMENT": 1, "*PART": 2, "*INCLUDE": 1, "*NODE": 1, "*END": 1}, r
    assert r["part_titles"] == ["real title", "*star title"], r
    assert r["includes"] == [], r      # `*INCLUDE` 바로 뒤의 `*NODE` 는 이름이 아니다


def test_run_modelmeta_passes_the_modeling_recipe_through(tmp_path, monkeypatch):
    """모델링 레시피 덱 반쪽(DF-RL3 — 사용자 결정 12-19 「modelmeta JSON recipe 칸으로 늘 싣는다」 · 같은 날 RB 검토 Q7 칸 이름
    modeling_recipe)은 바이너리 꼴 그대로 통과한다 · 옛 바이너리면 None."""
    deck = tmp_path / "d.k"
    deck.write_text(_EMPTY)
    recipe = {"format": "hwax-modeling-recipe", "version": 1, "parts": [{"pid": 4, "title": "FRAME", "deck": {"secid": 4, "t_mm": 0.4}}]}
    monkeypatch.setattr(km, "run_kooremapper", _fake_mm_writing({"model": {}, "parts": [], "modeling_recipe": recipe}))
    assert km.run_modelmeta(deck)["modeling_recipe"] == recipe
    monkeypatch.setattr(km, "run_kooremapper", _fake_mm_writing({"model": {}, "parts": []}))
    assert km.run_modelmeta(deck)["modeling_recipe"] is None
