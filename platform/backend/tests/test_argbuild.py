"""argbuild tests — positional/flag ordering + YAML serialization style."""
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
import yaml  # noqa: E402

from app.config import settings  # noqa: E402
from app.runner.argbuild import _dump_yaml, build_command  # noqa: E402
from kooremapper_core.argbuild import CardSerializationError  # noqa: E402


def _wd():
    return Path(tempfile.mkdtemp())


def test_positional_flags_after():
    b = build_command("map", {"single": True, "bent_mesh": "b.k", "flat_mesh": "f.k", "output": "o.k"}, _wd())
    assert b.error is None
    # positionals first, then flags (extract-surface requires this)
    assert b.argv == ["map", "b.k", "f.k", "o.k", "--single"], b.argv


def test_positional_valued_flag():
    b = build_command("prestress", {"ref_mesh": "r.k", "def_mesh": "d.k", "output": "o.dynain", "E": 210000, "strain": "green"}, _wd())
    assert b.error is None
    assert b.argv[:4] == ["prestress", "r.k", "d.k", "o.dynain"]
    assert "--E" in b.argv and "210000" in b.argv
    assert "--strain" in b.argv and "green" in b.argv


def test_yaml_structured_written():
    wd = _wd()
    b = build_command("relax", {"model": "m.k", "output": "r.k", "level": 3, "mode": "explicit"}, wd)
    assert b.argv[0]=="relax" and b.argv[1].endswith("config.yaml")
    cfg = yaml.safe_load((wd / "config.yaml").read_text())
    assert cfg == {"model": "m.k", "output": "r.k", "level": 3, "mode": "explicit"}


def test_yaml_freeform_verbatim():
    wd = _wd()
    config = {"base_model": "x.k", "output": "r", "operations": [{"type": "bend", "target_pid": 1}]}
    b = build_command("assemble", {"config": config}, wd)
    assert b.argv[0]=="assemble" and b.argv[1].endswith("config.yaml")
    cfg = yaml.safe_load((wd / "config.yaml").read_text())
    assert cfg == config


def test_dump_yaml_scalar_arrays_flow_mappings_block():
    text = _dump_yaml({"loads": [{"part": 1, "direction": [0, 0, 1]}], "material": {"E": 1.0, "nu": 0.3}})
    # scalar array inline (flow)
    assert "direction: [0, 0, 1]" in text
    # block sequence indented
    assert "loads:\n  - part: 1" in text
    # mapping stays block (not flow), so no inline brace for material
    assert "material:\n  E: 1.0" in text
    assert "{E:" not in text


def test_dump_yaml_nested_array_flow_inner():
    text = _dump_yaml({"operations": [{"shape": {"points": [[3, 3], [7, 3]]}}]})
    # inner coordinate arrays flow, outer block + indented
    assert "- [3, 3]" in text
    assert "points:\n" in text


def test_dump_yaml_multiline_card_literal_block():
    # 여러 줄 재질 카드는 `key: |` 리터럴 블록이어야 C++ 파서가 읽는다(따옴표 문자열이면 restack 층 mid=0).
    card = "*MAT_ELASTIC   \n$#     mid        ro         e        pr\n    MID001  7.85E-09    210000       0.3"
    cfg = {"layers": [{"thickness": 0.3, "material_card": card}]}
    text = _dump_yaml(cfg)
    assert "    material_card: |\n      *MAT_ELASTIC\n" in text, text
    assert "\"*MAT_ELASTIC" not in text
    back = yaml.safe_load(text)["layers"][0]["material_card"]
    assert back.splitlines() == [ln.rstrip() for ln in card.splitlines()]
    # 한 줄 문자열은 그대로(블록 아님)
    assert "note: plain" in _dump_yaml({"note": "plain"})


def test_dump_yaml_card_with_tab_is_rejected():
    # 탭을 펴면 탭 폭 가정(8/4)에 따라 뒤 칸이 밀린다 — 줄 중간 탭이면 RO 가 사라지고 E 가 'E-09' 가
    # 되는데 덱은 정상으로 보인다. 조용히 틀린 덱 대신 여기서 멈춘다.
    tabbed = "*MAT_ELASTIC_TITLE\nSubstrate\n        90\t7.85E-09\t2.10E+05\t0.3"
    with pytest.raises(CardSerializationError) as exc:
        _dump_yaml({"layers": [{"thickness": 0.3, "material_card": tabbed}]})
    assert "TAB" in str(exc.value) and "line 3" in str(exc.value)
    b = build_command("restack", {"config": {"base_model": "m.k", "output": "o",
        "operations": [{"type": "restack", "target_pid": 1,
                        "layers": [{"thickness": 0.3, "material_card": tabbed}]}]}}, _wd())
    assert b.error and "TAB" in b.error, b.error


def test_dump_yaml_card_with_cr_line_breaks_becomes_block():
    # \r\n 과 단독 \r 은 줄 구분자다. 단독 \r 은 그대로 내보내면 따옴표 한 줄이 되어 덱에 쓰레기가
    # 써지고 층 mid=0 이 됐다(수정 전 실측). 공백으로 쓴 같은 카드와 한 글자도 다르지 않아야 한다.
    lf = "*MAT_ELASTIC_TITLE\nSubstrate\n        90  7.85E-09  2.10E+05       0.3\n"
    for card in (lf.replace("\n", "\r\n"), lf.replace("\n", "\r")):
        text = _dump_yaml({"layers": [{"material_card": card}]})
        assert "  - material_card: |\n      *MAT_ELASTIC_TITLE\n" in text, text
        assert text == _dump_yaml({"layers": [{"material_card": lf}]})
        assert yaml.safe_load(text)["layers"][0]["material_card"] == lf


def test_dump_yaml_blank_card_is_rejected():
    # 공백·탭뿐인 카드는 정규화하면 내용 줄이 0 이다. 수정 전에는 따옴표 스칼라로 조용히 나가
    # rc=0 인 채 층 mid=0 짜리 덱이 됐다.
    with pytest.raises(CardSerializationError) as exc:
        _dump_yaml({"layers": [{"material_card": "\n   \n\t\n"}]})
    assert "blank" in str(exc.value)


def test_dump_yaml_card_with_leading_space_is_rejected():
    # 첫 줄이 공백으로 시작하면 YAML 이 `|2` 헤더를 붙이는데, 받는 쪽은 블록 들여쓰기를 '첫 내용
    # 줄' 기준으로 잡아 그 선행 공백을 먹는다(MID 칸이 밀린다). 애매하므로 거절한다.
    card = "  *MAT_ELASTIC_TITLE\nSubstrate\n        90  7.85E-09  2.10E+05       0.3\n"
    with pytest.raises(CardSerializationError):
        _dump_yaml({"layers": [{"material_card": card}]})


def test_dump_yaml_card_with_yaml_line_break_char_is_rejected():
    # 0x85/U+2028 은 블록으로는 나가지만 읽을 때 한 줄이 두 줄로 쪼개진다(카드 줄 수가 달라진다).
    for ch in ("\x85", "\u2028"):
        with pytest.raises(CardSerializationError):
            _dump_yaml({"layers": [{"material_card": f"*MAT_ELASTIC_TITLE\nSub{ch}strate\n        90  1.0\n"}]})


def test_dump_yaml_single_line_value_is_normalized():
    # 한 줄로 접히는 값도 정규화한 쪽이 나가야 한다(예전에는 원본이 나가 앞뒤 빈 줄이 되살아났다).
    text = _dump_yaml({"layers": [{"material_card": "\n\n*MAT_ELASTIC   \n\n"}]})
    assert text == "layers:\n  - material_card: '*MAT_ELASTIC'\n", text


def test_dump_yaml_card_with_leading_blank_line_stays_plain_block():
    # 카드 앞 빈 줄이 있으면 PyYAML 이 `|2` 명시 들여쓰기 헤더를 붙였고, C++ 파서는 그 '|2' 를
    # 카드 본문으로 읽어 덱에 그대로 썼다(mid=0). 카드 앞뒤 빈 줄은 의미가 없으므로 떼고 낸다.
    card = "\n\n*MAT_ELASTIC_TITLE\nSubstrate\n        90  7.85E-09  2.10E+05       0.3\n\n"
    text = _dump_yaml({"layers": [{"thickness": 0.3, "material_card": card}]})
    assert "    material_card: |\n      *MAT_ELASTIC_TITLE\n" in text, text
    assert "|2" not in text
    assert yaml.safe_load(text)["layers"][0]["material_card"] == card.strip("\n") + "\n"


def test_dump_yaml_card_round_trip_preserves_columns():
    # 왕복(dump → safe_load)이 원본 카드의 칸 위치를 그대로 돌려줘야 한다 —
    # 정규화는 줄 끝 공백·탭·앞뒤 빈 줄만 건드리고 칸을 옮기지 않는다.
    card = ("*MAT_PIECEWISE_LINEAR_PLASTICITY_TITLE\n"
            "7075-T6 aluminum\n"
            "$#     mid        ro         e        pr      sigy\n"
            "        90  2.70E-09  7.10E+04      0.33  4.50E+02\n")
    back = yaml.safe_load(_dump_yaml({"layers": [{"material_card": card}]}))
    assert back["layers"][0]["material_card"] == card


# ── 카드 목록(offset 의 material_cards) — 여러 줄 글이 든 목록은 `- |` 블록 항목으로 낸다. 예전엔 흐름 목록 안의 따옴표 한 줄이 되어
#    바이너리가 카드를 하나도 못 읽고 늘 rc 1 이었다 — 콘솔과 MCP 로는 층마다 다른 재질을 줄 수 없었다. ─────────────────────────────
_CARDS = ["*MAT_ELASTIC\n$#     mid        ro         e        pr\n     @MID@       2.0     12000      0.25\n",
          "*MAT_ELASTIC\n$#     mid        ro         e        pr\n     @MID@       3.0     34000      0.30\n"]
_LAYERS = {"source_pid": 1, "element_type": "solid", "thickness": 1, "num_layers": 1, "offset_direction": "+z",
           "connection_mode": "tied", "new_pid": 10, "material_cards": _CARDS}


def test_dump_yaml_list_of_cards_becomes_block_items():
    text = _dump_yaml({"material_cards": _CARDS, "target_pids": [1, 2], "keywords": ["*NODE", "*PART"]})
    assert text.count("  - |\n    *MAT_ELASTIC\n") == 2, text
    assert "target_pids: [1, 2]\nkeywords: ['*NODE', '*PART']\n" in text, text      # 한 줄 값 목록은 예전 그대로 흐름 꼴
    assert yaml.safe_load(text)["material_cards"] == _CARDS
    crlf = [c.replace("\n", "\r\n") for c in _CARDS]
    assert _dump_yaml({"material_cards": crlf}) == _dump_yaml({"material_cards": _CARDS})


def test_dump_yaml_list_of_cards_rejects_a_tab_like_a_single_card():
    with pytest.raises(CardSerializationError, match="TAB"):
        _dump_yaml({"material_cards": [_CARDS[0], _CARDS[1].replace("       3.0", "\t3.0")]})


def _layer_materials(deck: str) -> dict[int, tuple[int, str]]:
    """새 파트 번호 → (MID, 그 *MAT_ELASTIC 의 E) — 파트가 가리키는 재질이 제 층의 카드인지 본다."""
    lines, mids, young = deck.splitlines(), {}, {}
    for i, line in enumerate(lines):
        data = [x for x in lines[i + 1:i + 5] if not x.startswith("$")]
        if line == "*PART":
            pid, _, mid = data[1].split()[:3]
            mids[int(pid)] = int(mid)
        elif line == "*MAT_ELASTIC":
            mid, _, e = data[0].split()[:3]
            young[int(mid)] = e
    return {pid: (mid, young.get(mid)) for pid, mid in mids.items() if pid >= 10}


@pytest.mark.skipif(not settings.kooremapper_bin.exists(), reason="KooRemapper 바이너리 없음")
@pytest.mark.parametrize("op, cfg", [
    ("offset", {"model": "arc30_flat.k", "output": "o", **_LAYERS}),
    ("offset", {"base_model": "arc30_flat.k", "output": "o", "operations": [{"type": "offset", **_LAYERS}]}),
    ("assemble", {"base_model": "arc30_flat.k", "output": "o", "operations": [{"type": "offset", **_LAYERS}]}),
], ids=["offset", "offset-operations", "assemble"])
def test_offset_material_cards_reach_the_deck(op, cfg):
    """바이너리까지 — 플랫폼이 적은 설정으로 층마다 제 재질 카드가 덱에 들어간다(세 길 모두)."""
    import shutil
    import subprocess

    wd = _wd()
    shutil.copy(Path(__file__).resolve().parents[3] / "examples" / "arc30" / "arc30_flat.k", wd / "arc30_flat.k")
    b = build_command(op, {"config": cfg}, wd)
    assert b.error is None, b.error
    p = subprocess.run([str(settings.kooremapper_bin), *b.argv], cwd=wd, capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, (p.stdout + p.stderr)[-600:]
    got = _layer_materials((wd / "o.k").read_text(encoding="utf-8"))
    assert sorted(got) == [10, 11] and [got[10][1], got[11][1]] == ["12000", "34000"], got
    assert got[10][0] != got[11][0], got


def test_validation_error_propagates():
    b = build_command("map", {"bent_mesh": "b.k"}, _wd())
    assert b.error and "flat_mesh" in b.error


def test_unknown_op_error():
    b = build_command("nope", {}, _wd())
    assert b.error and "unknown" in b.error


def test_all_catalog_examples_build():
    """Every op's catalog example must build a command without error — guards
    against an argbuild/catalog change breaking any op (M14)."""
    from app.runner import catalog

    failures = []
    skipped = []
    for name in catalog.operation_names():
        op = catalog.get_operation(name)
        # 외부 작업은 로컬 argv 를 만들지 **않는 것이 계약**이다(다른 클러스터에서 돈다).
        # 여기서 제외하되, 제외한 것이 있다는 사실은 아래에서 단언한다 — 조용히 빠지면
        # "전부 통과" 가 "아무것도 안 봤다" 를 가린다.
        if op.get("invocation") == "external":
            skipped.append(name)
            continue
        args = (op.get("example") or {}).get("args") or {}
        b = build_command(name, args, _wd())
        if b.error:
            failures.append(f"{name}: {b.error}")
    assert not failures, "catalog examples that fail to build:\n" + "\n".join(failures)
    # 제외 목록은 외부 작업과 정확히 일치해야 한다(엉뚱한 op 가 제외로 새지 않게).
    assert skipped == [n for n in catalog.operation_names()
                       if catalog.get_operation(n).get("invocation") == "external"]


def test_matdb_defaults_to_bundled_db():
    """Omitting `database` for matdb injects the bundled library path (L8)."""
    from app.runner.argbuild import _BUNDLED_MATERIAL_DB

    b = build_command("matdb", {"model": "m.k", "output": "o.k", "mat_type": "MAT_ELASTIC"}, _wd())
    assert b.error is None
    cfg = b.written_files.get("config.yaml", "")
    assert str(_BUNDLED_MATERIAL_DB) in cfg, "bundled DB path not injected"
    # an explicit database is respected (not overridden)
    b2 = build_command("matdb", {"model": "m.k", "output": "o.k", "database": "custom.json"}, _wd())
    assert "custom.json" in b2.written_files.get("config.yaml", "")


# 12-03 「쓰는 쪽은 안 접는다」 — PyYAML 은 80칸이 넘는 흐름 목록 · 공백 든 값을 다음 줄로 접는다. 두 작성기(argbuild ·
# pyKooCAE 모듈) 모두 한 값을 한 줄로 내고 한글 경로를 글자 그대로 낸다.
_LONG_KO_PATH = ("/data/작업 폴더/아주 긴 한글 경로 이름이 들어간 모델 파일 이름 정말 긴 것/"
                 "그리고 더 긴 하위 폴더 이름 하나 더/또 하나의 아주 긴 하위 폴더 이름/model.k")
_LONG_LIST = list(range(1000, 1060))


def _one_line_values(text, cfg):
    # 이어진 줄(들여쓴 값 조각) 없이 키마다 한 줄 — 둘 다 맨 위 칸이고 목록은 흐름 꼴이거나 블록 꼴이다
    lines = text.splitlines()
    assert any(line == f"model: {_LONG_KO_PATH}" for line in lines), text
    return yaml.safe_load(text) == cfg


def test_dump_yaml_keeps_a_long_list_and_a_long_korean_path_on_one_line():
    cfg = {"model": _LONG_KO_PATH, "target_pids": _LONG_LIST}
    text = _dump_yaml(cfg)
    assert "target_pids: [" + ", ".join(map(str, _LONG_LIST)) + "]\n" in text, text
    assert len(text.splitlines()) == 2, text
    assert _one_line_values(text, cfg)


def test_pykoocae_module_config_keeps_a_long_list_and_a_long_korean_path_on_one_line():
    import importlib.util
    import stat

    src = Path(__file__).resolve().parents[2] / "integrations" / "pykoocae" / "kooremapper_module.py"
    spec = importlib.util.spec_from_file_location("_kr_pykoocae_module", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    wd = _wd()
    fake = wd / "fake_bin.sh"   # 설정 파일만 쓰고 바로 끝나는 가짜 바이너리
    fake.write_text("#!/bin/sh\nexit 0\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    case = wd / "case"
    case.mkdir()
    cfg = {"model": _LONG_KO_PATH, "target_pids": _LONG_LIST,
           "note": " ".join(f"word{i}" for i in range(40))}
    mod.KooRemapperModule(binary=str(fake)).run("assemble", str(case), config=cfg)
    text = (case / "config.yaml").read_text(encoding="utf-8")
    assert f"note: {cfg['note']}\n" in text, text
    # 블록 목록은 항목마다 한 줄 — 접힌 조각(값 없는 들여쓴 줄)이 없다
    assert all(line.lstrip().startswith(("- ", "model:", "target_pids:", "note:")) for line in text.splitlines()), text
    assert _one_line_values(text, cfg)


# ── 빈 인자 null(사용자 결정 2026-12-13 「플랫폼(argbuild)이 값이 None 인 인자를 YAML 에 쓰지 않는다(주지 않은 것과 같게). C++ 의 엄격 읽기는
#    그대로 두어, 사람이 손으로 쓴 YAML 의 key:(값 빠뜨림)는 rc 1 로 알린다」) — 예전엔 `center: null` 처럼 써서 바이너리가 rc 1 로 막았고,
#    맨 위 None 은 검증이 「None is not of type …」 으로 막았다. ──────────────────────────────────────────────────────────────────────────────

def _cfg(wd):
    return yaml.safe_load((wd / "config.yaml").read_text())


def test_none_structured_top_level_is_not_given():
    """구조형(relax) — None 인 선택 칸은 config.yaml 에 없다(주지 않은 것과 같다)."""
    wd = _wd()
    b = build_command("relax", {"model": "m.k", "output": "r.k", "level": None, "mode": "explicit"}, wd)
    assert b.error is None, b.error
    assert _cfg(wd) == {"model": "m.k", "output": "r.k", "mode": "explicit"}


def test_none_required_is_refused_like_a_missing_one():
    """필수 칸이 None 이면 빠진 것과 같은 글로 거절한다."""
    a = build_command("relax", {"model": None, "output": "r.k"}, _wd())
    b = build_command("relax", {"output": "r.k"}, _wd())
    assert a.error and a.error == b.error, (a.error, b.error)


def test_none_structured_nested_object_and_list_of_objects():
    """구조형의 object 칸 · 목록 안의 dict(cclip) — 그 안의 None 칸도 쓰지 않는다."""
    wd = _wd()
    args = {"model": "c.k", "output": "o", "calibration": {"point": {"deflection": 0.15, "force": None}},
            "clips": [{"pid": 2, "overtravel": None}], "material": None}
    b = build_command("cclip", args, wd)
    assert b.error is None, b.error
    assert _cfg(wd) == {"model": "c.k", "output": "o", "calibration": {"point": {"deflection": 0.15}}, "clips": [{"pid": 2}]}
    assert "null" not in (wd / "config.yaml").read_text()


def test_none_freeform_config_nested():
    """자유 형식(assemble) — config 의 맨 위 칸 · 목록 안 op 항목의 None 칸을 쓰지 않는다."""
    wd = _wd()
    config = {"base_model": "x.k", "output": "r", "verbose": None,
              "operations": [{"type": "wrap", "target_pid": 1, "center": None, "tension": None}]}
    b = build_command("assemble", {"config": config}, wd)
    assert b.error is None, b.error
    assert _cfg(wd) == {"base_model": "x.k", "output": "r", "operations": [{"type": "wrap", "target_pid": 1}]}


def test_none_positional_config_role():
    """위치형 op 의 config 칸(squeeze) — 그 YAML 파일에도 None 칸을 쓰지 않는다."""
    wd = _wd()
    cfg = {"parts": [{"pid": 1, "eps_x": -0.01, "eps_y": None, "eps_z": 0.0}], "material": {"E": 210000.0, "nu": None}}
    b = build_command("squeeze", {"mesh": "model.k", "config": cfg, "output": "s1"}, wd)
    assert b.error is None, b.error
    assert _cfg(wd) == {"parts": [{"pid": 1, "eps_x": -0.01, "eps_z": 0.0}], "material": {"E": 210000.0}}


def test_none_flags_are_not_written():
    """플래그는 지금처럼 None 이면 쓰지 않는다 — 이제 검증도 막지 않는다(주지 않은 것과 같은 argv)."""
    given = {"ref_mesh": "r.k", "def_mesh": "d.k", "output": "o.dynain", "strain": "green"}
    b = build_command("prestress", {**given, "E": None, "csv": None}, _wd())
    assert b.error is None, b.error
    assert b.argv == build_command("prestress", given, _wd()).argv


def test_none_list_items_are_kept_so_positions_do_not_shift():
    """목록 항목의 None 은 빼지 않는다 — 빼면 [0, None] 이 [0] 으로 자리가 밀린다. 그대로 쓴 null 은 받는 칸의 리더가 정한다 — 수 목록 칸
    (wrap center 같은 Q5 칸)은 rc 1(아래 바이너리 시험) · 글자 목록은 글자 「null」 · 그 밖의 리더는 제 규칙(extract-parts parts 는 말없이 뺀다)."""
    wd = _wd()
    b = build_command("wrap", {"config": {"model": "c.k", "output": "w", "target_pid": [1], "center": [0, None]}}, wd)
    assert b.error is None, b.error
    assert "center: [0, null]" in (wd / "config.yaml").read_text()


@pytest.mark.skipif(not settings.kooremapper_bin.exists(), reason="KooRemapper 바이너리 없음")
def test_none_list_item_in_a_number_list_key_is_refused_by_the_binary():
    """바이너리까지 — 수 목록 칸(wrap center)의 None 항목은 그대로 쓰여 「center 를 수로 읽지 못했다」 rc 1 이다(산출 없음 · 검토 rvpy11 —
    목록 None 의 바이너리 rc 시험이 없었다)."""
    import shutil
    import subprocess

    wd = _wd()
    shutil.copy(Path(__file__).resolve().parents[3] / "examples" / "wrap" / "cylinder_2layer.k", wd / "cylinder_2layer.k")
    b = build_command("wrap", {"config": {"model": "cylinder_2layer.k", "output": "w", "target_pid": [1, 2], "axis": "z",
                                          "tension": 100, "E": 210000, "nu": 0.3, "center": [0, None]}}, wd)
    assert b.error is None, b.error
    p = subprocess.run([str(settings.kooremapper_bin), *b.argv], cwd=wd, capture_output=True, text=True, timeout=300)
    assert p.returncode == 1 and "center" in p.stdout + p.stderr and not (wd / "w.k").exists(), (p.stdout + p.stderr)[-400:]


@pytest.mark.skipif(not settings.kooremapper_bin.exists(), reason="KooRemapper 바이너리 없음")
@pytest.mark.parametrize("key", ["center", "tension"])
def test_none_wrap_runs_like_the_key_left_out(key):
    """바이너리까지 — 카탈로그 wrap 예제의 수 칸(center · tension)을 None 으로 주면 그 칸을 뺀 것과 rc · 마지막 글 · 산출이 같다. center 를
    빼면 자동 중심(rc 0), tension 을 빼면 바이너리가 「tension must be non-zero」 로 막는다(기본값 없음). 예전엔 `key: null` 을 써서 둘 다
    「<키> 를 수(목록)로 읽지 못했다」 rc 1 이었다."""
    import shutil
    import subprocess

    example = Path(__file__).resolve().parents[3] / "examples" / "wrap" / "cylinder_2layer.k"
    base = {"model": "cylinder_2layer.k", "output": "cylinder_wrapped", "target_pid": [1, 2], "axis": "z",
            "tension": 100, "E": 210000, "nu": 0.3}
    got = []
    for cfg in ({k: v for k, v in base.items() if k != key}, {**base, key: None}):
        wd = _wd()
        shutil.copy(example, wd / example.name)
        b = build_command("wrap", {"config": cfg}, wd)
        assert b.error is None, b.error
        p = subprocess.run([str(settings.kooremapper_bin), *b.argv], cwd=wd, capture_output=True, text=True, timeout=300)
        said = [line for line in (p.stdout + p.stderr).splitlines() if line.startswith("[ERROR]")]
        out = wd / "cylinder_wrapped.k"
        got.append((p.returncode, said[-1:], out.read_bytes() if out.exists() else None))
    assert got[0] == got[1], (got[0][:2], got[1][:2])
    assert got[0][0] == (0 if key == "center" else 1), got[0][:2]


# ── 소수부가 0 인 실수(사용자 결정 2026-12-14 U1 「플랫폼(argbuild)이 소수부가 0 인 실수를 정수로 써서 넘긴다(None 빼기와 같은 자리 · 실수 칸은
#    `2` 를 받으므로 뜻이 같다) — 바이너리 규칙과 사람이 쓴 YAML 의 `1.5` rc 1 은 그대로」) — 예전엔 정수 칸의 2.0 을 `2.0` 으로 써서 바이너리의
#    정수 칸 엄격 읽기가 rc 1 로 막았다(검토 rvcpp11 — 카탈로그 예제의 정수 칸을 실수로 바꾸면 열하나 op 이 rc 1). ──────────────────────────

def test_whole_float_structured_top_level_is_written_as_an_int():
    """구조형(relax) — level 2.0 은 `level: 2`, 소수부가 있는 실수는 그대로."""
    wd = _wd()
    b = build_command("relax", {"model": "m.k", "output": "r.k", "level": 2.0, "drterm": 100.5, "endtime": 1.0}, wd)
    assert b.error is None, b.error
    text = (wd / "config.yaml").read_text()
    assert "level: 2\n" in text and "drterm: 100.5\n" in text and "endtime: 1\n" in text, text


def test_whole_float_nested_dict_and_list_values_and_what_is_left_alone():
    """중첩 dict · 목록 안 값까지 바꾸고, bool · 소수부가 있는 실수 · 2^53 넘는 큰 값 · NaN · inf 는 그대로."""
    wd = _wd()
    config = {"base_model": "x.k", "output": "r", "verbose": True, "big": 1e20, "nan": float("nan"), "inf": float("-inf"),
              "operations": [{"type": "bend", "target_pid": [1.0, 2.0], "radius": 12.5, "angle": -90.0}]}
    b = build_command("assemble", {"config": config}, wd)
    assert b.error is None, b.error
    text = (wd / "config.yaml").read_text()
    assert "target_pid: [1, 2]\n" in text and "radius: 12.5\n" in text and "angle: -90\n" in text, text
    assert "verbose: true\n" in text and "big: 1.0e+20\n" in text and "nan: .nan\n" in text and "inf: -.inf\n" in text, text


def test_whole_float_flags_are_written_as_ints():
    """위치형 op 의 플래그 값도 같다(prestress --E 210000.0 → 210000)."""
    given = {"ref_mesh": "r.k", "def_mesh": "d.k", "output": "o.dynain", "E": 210000, "strain": "green"}
    b = build_command("prestress", {**given, "E": 210000.0}, _wd())
    assert b.error is None, b.error
    assert b.argv == build_command("prestress", given, _wd()).argv


def _ints_to_floats(o):
    if isinstance(o, dict):
        return {k: _ints_to_floats(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_ints_to_floats(v) for v in o]
    return float(o) if isinstance(o, int) and not isinstance(o, bool) else o


def test_whole_float_every_catalog_example_builds_the_same_command():
    """카탈로그 예제 전수 — 인자의 정수를 모두 실수로 바꾼 변형이 원래 예제와 같은 argv · 같은 설정 파일을 낸다(그러면 바이너리 동작도 같다 —
    바이너리로 재는 쪽은 회귀 tools/regress/test_argbuild_whole_floats.py)."""
    from app.runner import catalog

    changed = []
    for op in catalog.operation_names():
        entry = catalog.get_operation(op)
        args = (entry.get("example") or {}).get("args")
        if entry.get("invocation") == "external" or not isinstance(args, dict):
            continue
        floats = _ints_to_floats(args)
        if floats == args and repr(floats) == repr(args):
            continue
        got = []
        for a in (args, floats):
            wd = _wd()
            b = build_command(op, a, wd)
            got.append((b.error, [t.replace(str(wd), "<WD>") for t in b.argv], b.written_files))
        changed.append(op)
        assert got[0] == got[1], (op, got[0][:2], got[1][:2])
    assert len(changed) >= 11, changed


# ── pyKooCAE 연동 모듈 작성기(사용자 결정 2026-12-14 N2 「None 인 dict 칸을 빼고 쓴다(목록 항목의 None 은 그대로 · 모듈은 kooremapper-core 없이도
#    돌아야 하니 같은 꼴의 사본)」 · U3 「모듈의 YAML 쓰기에 argbuild 의 흐름 꼴 목록 규칙을 같이 싣는다」) — 예전엔 None 을 `key: null` 로,
#    스칼라 목록을 블록(`- 0` 줄들)으로 써서 바이너리의 수 목록 칸(Q5 — 괄호 목록만)에서 rc 1 이었다. ─────────────────────────────────────────

def _pykoocae_module():
    import importlib.util

    src = Path(__file__).resolve().parents[2] / "integrations" / "pykoocae" / "kooremapper_module.py"
    spec = importlib.util.spec_from_file_location("_kr_pykoocae_module_n2", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fake_binary(wd):
    import stat

    fake = wd / "fake_bin.sh"   # 설정 파일만 쓰고 바로 끝나는 가짜 바이너리
    fake.write_text("#!/bin/sh\nexit 0\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    return fake


def test_pykoocae_module_drops_none_dict_keys_and_keeps_list_items():
    """N2 — 모듈도 None 인 dict 칸을 쓰지 않는다(맨 위 · 목록 안 dict) · 목록 항목의 None 은 자리가 밀리지 않게 그대로."""
    mod, wd = _pykoocae_module(), _wd()
    case = wd / "case"
    case.mkdir()
    cfg = {"model": "a.k", "center": None, "operations": [{"type": "bend", "radius": None, "target_pid": [1, None]}]}
    mod.KooRemapperModule(binary=str(_fake_binary(wd))).run("assemble", str(case), config=cfg)
    got = yaml.safe_load((case / "config.yaml").read_text(encoding="utf-8"))
    assert got == {"model": "a.k", "operations": [{"type": "bend", "target_pid": [1, None]}]}, got


def test_pykoocae_module_writes_lists_like_argbuild():
    """U3 — 스칼라 목록은 흐름 꼴 · 목록이 든 목록은 들여 쓴 블록(안의 스칼라 목록은 흐름 꼴) — argbuild 가 쓰는 글과 같다."""
    mod, wd = _pykoocae_module(), _wd()
    case = wd / "case"
    case.mkdir()
    cfg = {"model": "m.k", "target_pid": [1, 2], "loads": [{"part": 10, "direction": [0, 0, -1], "curve": [[0, 0], [0.001, 1]]}]}
    mod.KooRemapperModule(binary=str(_fake_binary(wd))).run("load", str(case), config=cfg)
    text = (case / "config.yaml").read_text(encoding="utf-8")
    assert "target_pid: [1, 2]\n" in text and "    direction: [0, 0, -1]\n" in text, text
    assert "    curve:\n      - [0, 0]\n      - [0.001, 1]\n" in text, text
    assert text == _dump_yaml(cfg), (text, _dump_yaml(cfg))


_MODULE_CASES = {
    # 수 목록 칸 — wrap center(수 둘) · load direction(수 셋) · curve 항목(수 둘) · indent points 항목(수 둘). None 칸 하나씩(기본값이 있는 칸).
    "wrap_center": ("wrap", "wrap/cylinder_2layer.k", {"model": "cylinder_2layer.k", "output": "cylinder_wrapped", "target_pid": [1, 2], "axis": "z",
                             "tension": 100, "E": 210000, "nu": 0.3, "center": [0, 0]}),
    "load_direction_curve": ("load", "load/mesh.k", {"model": "mesh.k", "output": "mesh_loaded.k", "loads": [
        {"part": 10, "mode": "pressure", "value": 1, "direction": [0, 0, 1], "select": "tied", "angle": 45, "set_id": None,
         "curve": [[0, 0], [0.001, 1], [0.01, 1]]}]}),
    "indent_points": ("indent", "indent/small/block.k", {"base_model": "block.k", "output": "indent_result", "material": {"E": 210000, "nu": 0.3}, "operations": [
        {"type": "indent", "target_pid": 1, "plane": "xy", "direction": "-z", "depth": 0.5, "r1": 0.5, "r2": 1, "bottom_ratio": None,
         "stress": True, "shape": {"type": "polygon", "points": [[3, 3], [7, 3], [7, 7], [3, 7]]}}]}),
    "offset_material_cards": ("offset", "arc30/arc30_flat.k", {"model": "arc30_flat.k", "output": "o", **_LAYERS}),
}


@pytest.mark.skipif(not settings.kooremapper_bin.exists(), reason="KooRemapper 바이너리 없음")
@pytest.mark.parametrize("case_name", sorted(_MODULE_CASES))
def test_pykoocae_module_config_runs_on_the_binary_like_argbuild(case_name):
    """바이너리까지 — 모듈이 쓴 설정을 바이너리가 rc 0 으로 받고(run 은 rc ≠ 0 이면 RuntimeError), 그 글이 플랫폼 길(argbuild)이 같은 설정으로
    쓰는 글과 같다. 예전 모듈은 수 목록을 블록 꼴로 · None 을 null 로 써서 이 칸들에서 rc 1 이었다."""
    import shutil

    op, deck, cfg = _MODULE_CASES[case_name]
    case = _wd()
    shutil.copy(Path(__file__).resolve().parents[3] / "examples" / deck, case / Path(deck).name)
    made = _pykoocae_module().KooRemapperModule(binary=str(settings.kooremapper_bin)).run(op, str(case), config=cfg)
    assert [m for m in made if m.endswith(".k")], made
    platform = build_command(op, {"config": cfg}, _wd())
    assert platform.error is None, platform.error
    assert (case / "config.yaml").read_text(encoding="utf-8") == platform.written_files["config.yaml"]
