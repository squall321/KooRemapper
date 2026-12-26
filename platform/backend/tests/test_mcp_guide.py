# 앱 입구 get_guide 의 대표 업무 표(guide.json — 포털 공통 계약 R2 · R3)가 server.py 와 맞나 — 도구 이름 · 입구 · 쓰기 표지
"""계획 docs/01-plan/features/mcp-guide-1202.plan.md §2 B. MCP 는 백엔드 venv 에서 import 하지 못해 소스를 읽어 견준다(test_parity 와 같은 길).

업무 표의 도구가 하나라도 없는 이름이면 에이전트는 없는 도구를 부르라는 안내를 받는다 — 도구 이름을 바꾸거나 지우는 커밋이 이 표를 함께
쓸게 하는 관문이다. 「확인할 쓰기」 에 읽기 도구가 들거나, 차례 안의 쓰기 도구가 「확인할 쓰기」 에서 빠지면 사람에게 묻지 않고 쓰게 된다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_MCP = Path(__file__).resolve().parents[2] / "mcp_server"
_READ_PRESETS = {"_READ", "_AUTO_RO"}


def _tools() -> dict[str, str]:
    src = (_MCP / "server.py").read_text(encoding="utf-8")
    return {name: ann for ann, name in re.findall(r"^@mcp\.tool\(annotations=(_\w+)[^)]*\)\s*\n(?:async )?def (\w+)", src, re.M)}


def test_every_workflow_names_real_tools_and_confirms_every_write():
    guide = json.loads((_MCP / "guide.json").read_text(encoding="utf-8"))
    tools = _tools()
    assert guide["entry"] == "get_guide" and tools.get("get_guide") == "_READ"
    wf = guide["workflows"]
    assert 2 <= len(wf) <= 5, "대표 업무는 둘 ~ 다섯(포털 계약 R2)"
    assert len({w["key"] for w in wf}) == len(wf)
    for w in wf:
        named = set(w["steps"]) | {w["entry_tool"]} | set(w["writes"])
        missing = sorted(n for n in named if n not in tools)
        assert not missing, (w["key"], "없는 도구", missing)
        assert w["entry_tool"] in w["steps"], (w["key"], "입구 도구가 차례에 없다")
        reads_in_writes = sorted(n for n in w["writes"] if tools[n] in _READ_PRESETS)
        assert not reads_in_writes, (w["key"], "읽기 도구가 확인할 쓰기에", reads_in_writes)
        unconfirmed = sorted(n for n in w["steps"] if tools[n] not in _READ_PRESETS and n not in w["writes"])
        assert not unconfirmed, (w["key"], "차례 안의 쓰기 도구가 확인할 쓰기에서 빠졌다", unconfirmed)
        assert w["purpose"].strip() and w["title"].strip()


def test_every_attention_kind_has_a_next_tool():
    """지금 볼 것의 갈래마다 이어서 부를 도구가 있다 — 갈래를 더하고 짝을 빠뜨리면 get_guide 가 통째로 KeyError 로 끝난다."""
    src = (_MCP / "server.py").read_text(encoding="utf-8")
    table = re.search(r"^_ATTENTION_TOOL = \{(.*?)^\}", src, re.M | re.S).group(1)
    pairs = dict(re.findall(r'"(\w+)": lambda i: \("(\w+)"', table))
    service = (_MCP.parent / "backend/app/modules/attention/services.py").read_text(encoding="utf-8")
    kinds = set(re.findall(r'_item\("(?:error|warn|info)", "(\w+)"', service))
    assert kinds and set(pairs) == kinds
    tools = _tools()
    assert all(tools.get(name) == "_READ" for name in pairs.values()), pairs
