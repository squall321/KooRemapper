"""Translate (operation, args) into an actual KooRemapper invocation.

The runner executes with cwd = the session storage dir, so file references are
plain filenames (relative paths resolve naturally, exactly like the examples).

Invocation models (driven by the catalog entry):
  positional : argv = [op, *flags, *ordered_positionals]
               - role flag    : boolean→[flag]; valued→[flag, str(value)]
               - role config  : write args[name] dict to <name>.yaml, use that path
               - else         : use args[name] as the positional token (filename/value)
  yaml/structured : build a nested dict from each param's yaml_path, write config.yaml
  yaml/freeform   : write args["config"] verbatim to config.yaml
In both yaml cases argv = [op, "config.yaml"].
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from kooremapper_core import catalog



class _KDumper(yaml.SafeDumper):
    """YAML dumper matching KooRemapper's custom C++ parser expectations:
    - block sequences are INDENTED under their key (`  - item`), and
    - scalar-only collections use flow style (`[0, 0, 1]`, `[1, 2, 3]`, `[3, 3]`).
    This reproduces the style of the example .yaml files the parser was built for.
    """


def _increase_indent(self, flow=False, indentless=False):  # noqa: ANN001
    return super(_KDumper, self).increase_indent(flow, False)


_KDumper.increase_indent = _increase_indent  # type: ignore[assignment]


def _represent_list(dumper, data):  # noqa: ANN001
    # Scalar-only sequences → flow ([0, 0, 1] / [1, 2, 3]); anything containing a
    # mapping or nested list → block (one indented `- ` per item). Mappings always
    # stay block (the C++ parser is line-oriented).
    # 여러 줄 글이 든 목록(offset 의 material_cards)도 블록으로 낸다 — 흐름 목록 안에서는 `|` 를 쓸 수 없어 카드가 따옴표 한 줄이 되고,
    # 바이너리는 `- |` 항목만 카드로 읽으므로 늘 rc 1 이었다.
    scalar = all(isinstance(x, (int, float, str, bool)) or x is None for x in data) and not any(
        isinstance(x, str) and "\n" in _normalize_block_text(x).rstrip("\n") for x in data)
    return dumper.represent_sequence(
        "tag:yaml.org,2002:seq", data, flow_style=scalar
    )


_KDumper.add_representer(list, _represent_list)


# Job.args is stored as JSONB, which does NOT preserve key order. KooRemapper's
# YAML parser was order-sensitive until 2026-12-23 (it needed the discriminator `type`/`action` key
# before the type-specific fields — e.g. indent reads r1/r2 into a default
# profile if `type` hasn't been seen yet). Emit those keys first in every mapping.
_PRIORITY_KEYS = ("type", "action")


def _represent_dict(dumper, data):  # noqa: ANN001
    keys = [k for k in _PRIORITY_KEYS if k in data] + [k for k in data if k not in _PRIORITY_KEYS]
    return dumper.represent_mapping("tag:yaml.org,2002:map", [(k, data[k]) for k in keys])


_KDumper.add_representer(dict, _represent_dict)


# 여러 줄 문자열(material_card 등)은 리터럴 블록 `key: |` 로 나가야 한다. PyYAML 이 블록 표기를
# 포기해 따옴표 문자열 한 줄이 되면 C++ 파서는 그 한 줄을 카드로 읽어 조용히 mid=0 짜리 덱을 낸다.
# 그래서 뜻이 없는 차이(줄 끝 공백, 줄 구분자 표기, 카드 앞뒤 빈 줄)는 정규화하고, 칸 위치를 흔들거나
# 블록으로 내보낼 수 없는 카드는 조용히 넘기지 않고 거절한다 — 애매한 카드는 오답 덱보다 실패가 낫다.
_CARD_BREAKS = "\x85  "  # YAML 이 줄바꿈으로 읽는 문자들(블록에 그대로 나가면 줄이 쪼개진다)


class CardSerializationError(ValueError):
    """여러 줄 카드를 리터럴 블록으로 안전하게 내보낼 수 없다(조용한 오답 덱 대신 실패시킨다)."""


def _normalize_block_text(data: str) -> str:
    # \r\n 과 단독 \r 은 줄 구분자이므로 \n 으로 통일한다. 줄 끝 공백과 카드 앞뒤 빈 줄은 고정 폭
    # 카드에서 뜻이 없다. 어느 것도 칸 위치(10칸 정렬)를 바꾸지 않는다.
    text = data.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines) + "\n" if lines else ""


def _check_block_card(text: str) -> None:
    """블록으로 내보내면 조용히 뜻이 바뀌는 카드를 거절한다(TAB·줄바꿈 문자·첫 줄 선행 공백)."""
    for i, line in enumerate(text.rstrip("\n").split("\n"), start=1):
        if "\t" in line:
            # 탭을 펴면 탭 폭 가정(8? 4?)에 따라 뒤 칸이 밀린다 → RO 가 사라지는 식으로 조용히 틀린다.
            raise CardSerializationError(
                f"material_card line {i} contains a TAB — "
                "LS-DYNA 고정폭 카드는 공백으로 칸을 맞추십시오"
            )
        bad = next((ch for ch in line if ch in _CARD_BREAKS), None)
        if bad is not None:
            # 블록으로는 나가지만 읽을 때 한 줄이 두 줄로 쪼개진다(카드 줄 수가 달라진다).
            raise CardSerializationError(
                f"material_card line {i} contains U+{ord(bad):04X}, which YAML reads as a line "
                "break — 줄바꿈은 \\n 만 쓰십시오"
            )
    if text.startswith(" "):
        # 첫 줄이 공백으로 시작하면 YAML 은 `|2` 명시 들여쓰기 헤더를 붙이는데, 받는 쪽은 블록
        # 들여쓰기를 '첫 내용 줄' 기준으로 잡아 그 선행 공백을 먹는다 → MID 칸이 밀린다.
        raise CardSerializationError(
            "material_card 의 첫 줄이 공백으로 시작합니다 — "
            "카드는 *KEYWORD 줄로 시작해야 합니다(선행 공백을 떼십시오)"
        )
    if not yaml.emitter.Emitter(io.StringIO()).analyze_scalar(text).allow_block:
        # 위에서 걸러낸 것 말고도 emitter 가 블록을 포기하는 입력이 있으면(특수 문자 등) 따옴표
        # 스칼라로 조용히 떨어진다. 그게 바로 원래 결함이므로 여기서 멈춘다.
        raise CardSerializationError(
            "material_card 를 YAML 리터럴 블록으로 내보낼 수 없습니다 — "
            "카드에 제어·특수 문자가 있는지 확인하십시오"
        )


def _represent_str(dumper, data):  # noqa: ANN001
    text = _normalize_block_text(data)
    if "\n" in text.rstrip("\n"):
        _check_block_card(text)
        return dumper.represent_scalar("tag:yaml.org,2002:str", text, style="|")
    if not text and ("\n" in data or "\r" in data):
        # 여러 줄이었는데 내용 줄이 하나도 남지 않았다 = 빈 카드. 통과시키면 mid=0 덱이 된다.
        raise CardSerializationError("material_card is blank — 카드 내용이 없습니다")
    # 한 줄로 접히는 값도 정규화한 쪽을 내보낸다(원본을 내보내면 앞뒤 빈 줄·TAB 가 되살아난다).
    return dumper.represent_scalar("tag:yaml.org,2002:str", text.rstrip("\n"))


_KDumper.add_representer(str, _represent_str)


def _dump_yaml(obj) -> str:
    # width 무한 — PyYAML 은 80칸이 넘는 흐름 목록 · 공백 든 값 · 따옴표 값을 다음 줄로 접는다. 읽는 쪽이 이어 읽어도(12-03
    # 「쓰는 쪽은 안 접고 읽는 쪽은 이어 읽는다」) 쓰는 쪽은 한 값을 한 줄로 낸다.
    return yaml.dump(
        obj, Dumper=_KDumper, default_flow_style=False, allow_unicode=True, sort_keys=False,
        width=float("inf"),
    )


@dataclass
class BuiltCommand:
    argv: list[str]  # WITHOUT the binary path (runner prepends it)
    written_files: dict[str, str] = field(default_factory=dict)  # filename -> yaml text (audit)
    error: str | None = None


def _drop_none(value: Any) -> Any:
    """값이 None 인 dict 칸을 뺀다 — 중첩 dict · 목록 안의 dict 도(사용자 결정 2026-12-13 「플랫폼(argbuild)이 값이 None 인 인자를 YAML 에
    쓰지 않는다(주지 않은 것과 같게)」). 예전엔 `center: null` 처럼 써서 바이너리의 엄격 읽기가 rc 1 로 막았다(손으로 쓴 `key:` 는 그대로 rc 1).
    목록의 None 항목은 빼지 않는다 — 빼면 뒤 항목의 자리가 밀려 다른 값이 된다. 그대로 쓴 `null` 은 받는 칸의 리더가 정한다 — 수 목록 칸
    (direction · center · curve 항목 · points 항목 — Q5)은 rc 1, 글자 목록은 글자 「null」 로 읽고, 그 밖의 리더는 제 규칙(extract-parts 의
    parts 는 말없이 뺀다 — 12-14 잼 · 다른 op 리더의 수 칸은 다음 물결 U4)."""
    if isinstance(value, dict):
        return {k: _drop_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_drop_none(v) for v in value]
    return value


_EXACT_INT = 2 ** 53   # 이보다 작은 크기의 실수만 정수로 정확히 나타난다(배정도 가수 53 비트)


def _whole_floats_as_int(value: Any) -> Any:
    """소수부가 0 인 실수를 정수로 바꾼다 — 중첩 dict · 목록 안 값까지(사용자 결정 2026-12-14 「플랫폼(argbuild)이 소수부가 0 인 실수를 정수로
    써서 넘긴다(None 빼기와 같은 자리 · 실수 칸은 `2` 를 받으므로 뜻이 같다) — 바이너리 규칙과 사람이 쓴 YAML 의 `1.5` rc 1 은 그대로」).
    잡 인자(JSONB)나 MCP 손님이 정수 칸에 2.0 을 실어 오면 예전엔 `2.0` 으로 써서 바이너리의 정수 칸 엄격 읽기가 rc 1 로 막았다.
    bool · 소수부가 있는 실수 · 정수로 정확히 나타나지 않는 큰 값(|x| ≥ 2^53) · NaN · inf 는 그대로 둔다."""
    if isinstance(value, float):
        return int(value) if value.is_integer() and abs(value) < _EXACT_INT else value   # NaN · inf 는 is_integer() 가 거짓
    if isinstance(value, dict):
        return {k: _whole_floats_as_int(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_whole_floats_as_int(v) for v in value]
    return value


def _set_dotted(d: dict, dotted: str, value: Any) -> None:
    keys = dotted.split(".")
    cur = d
    for k in keys[:-1]:
        cur = cur.setdefault(k, {})
    cur[keys[-1]] = value


def build_command(op: str, args: dict, work_dir: Path,
                  material_db_default: str | None = None) -> BuiltCommand:
    entry = catalog.get_operation(op)
    if entry is None:
        return BuiltCommand(argv=[], error=f"unknown operation: {op}")

    # matdb convenience: if no database given and a default library path is
    # provided by the caller, inject it (so callers can use a bundled DB).
    if op == "matdb" and not args.get("database") and material_db_default:
        args = {**args, "database": str(material_db_default)}

    # 값이 None 인 인자는 주지 않은 것과 같다(사용자 결정 2026-12-13) — 검증 앞에서 빼므로 필수 인자면 「빠졌다」 로 거절되고, 선택 인자면
    # 플래그 · 위치 인자 · YAML 칸 어디에도 쓰이지 않는다. 그 안의 dict 칸도 같다(_drop_none — 목록 항목의 None 은 그대로).
    # 같은 자리에서 소수부가 0 인 실수(2.0)를 정수로 바꾼다(_whole_floats_as_int — 사용자 결정 2026-12-14 U1).
    args = _whole_floats_as_int(_drop_none(args))

    # Validate against the op's JSON Schema first.
    errs = catalog.validate_args(op, args)
    if errs:
        return BuiltCommand(argv=[], error="; ".join(errs))

    params = entry.get("params", [])
    invocation = entry.get("invocation")

    # 외부 작업(다른 클러스터에서 도는 것)은 여기서 argv 를 만들지 않는다. 워커가 그 앞에서
    # 갈라 나가지만, 그 분기를 누가 빠뜨리면 여기로 떨어진다 — 빈 argv 로 조용히 "성공" 하는
    # 대신 어디서 도는 작업인지 말한다.
    if invocation == "external":
        return BuiltCommand(
            argv=[],
            error=f"'{op}' is an external operation — it runs on another cluster, "
                  f"not via the local binary",
        )

    # 카드를 안전하게 직렬화할 수 없으면 덱을 내지 않고 오류로 돌려준다(조용한 mid=0 덱 방지).
    try:
        if invocation == "positional":
            return _build_positional(op, entry, params, args, work_dir)
        if invocation == "yaml":
            return _build_yaml(op, entry, params, args, work_dir)
    except CardSerializationError as exc:
        return BuiltCommand(argv=[], error=str(exc))
    return BuiltCommand(argv=[], error=f"unknown invocation: {invocation}")


def _build_positional(op, entry, params, args, work_dir) -> BuiltCommand:
    flags: list[str] = []
    positionals: list[tuple[int, str]] = []
    written: dict[str, str] = {}

    for p in params:
        name, role = p["name"], p["role"]
        if name not in args and not p.get("required"):
            if role == "flag":
                continue
            # optional positional omitted
            continue
        val = args.get(name)
        if role == "flag":
            flag = p.get("flag") or f"--{name}"
            if p["type"] == "boolean":
                if bool(val):
                    flags.append(flag)
            elif val is not None:
                flags.extend([flag, str(val)])
        elif role == "config" or p["type"] == "config":
            fname = f"{name}.yaml"
            text = _dump_yaml(val or {})
            (work_dir / fname).write_text(text, encoding="utf-8")
            written[fname] = text
            positionals.append((p.get("order", len(positionals)), fname))
        else:  # input_file / output / value
            positionals.append((p.get("order", len(positionals)), str(val)))

    positionals.sort(key=lambda t: t[0])
    # Positionals FIRST, then flags: extract-surface requires positionals before
    # options, and the other positional ops (map/prestress/shellmap/generate)
    # accept flags in either position.
    argv = [op, *[v for _, v in positionals], *flags]
    return BuiltCommand(argv=argv, written_files=written)


def _build_yaml(op, entry, params, args, work_dir) -> BuiltCommand:
    style = entry.get("config_style")
    if style == "freeform":
        config = args.get("config") or {}
        if not isinstance(config, dict):
            return BuiltCommand(argv=[], error="`config` must be an object")
    else:  # structured
        config = {}
        for p in params:
            name = p["name"]
            if name not in args:
                continue
            path = p.get("yaml_path") or name
            _set_dotted(config, path, args[name])

    text = _dump_yaml(config)
    cfg_path = work_dir / "config.yaml"
    cfg_path.write_text(text, encoding="utf-8")
    # Absolute path so ops that resolve companion files (dat_file, model, …)
    # relative to the CONFIG's directory (e.g. warpage/bend) find them in the
    # session dir. cwd is already the session dir, so this is strictly safer.
    return BuiltCommand(argv=[op, str(cfg_path)], written_files={"config.yaml": text})
